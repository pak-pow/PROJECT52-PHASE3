"""Pure-Python AST-based mutation testing engine for PulseTest."""

import ast
import copy
import sqlite3
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Type

from app.models.mutation_run import MutationRunDAO

BINOP_MUTATIONS: Dict[Type[ast.operator], Type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv,
}

CMP_MUTATIONS: Dict[Type[ast.cmpop], Type[ast.cmpop]] = {
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}


@dataclass
class MutantSpec:
    """Describes a single-point AST mutation candidate."""

    mutant_id: int
    operator_type: str
    line: int
    original: str
    mutated: str
    source_code: str


class _SingleSiteMutator(ast.NodeTransformer):
    """Applies one targeted mutation at a specific candidate index."""

    def __init__(self, target_index: int) -> None:
        self.target_index = target_index
        self.current_index = -1
        self.applied: Optional[Tuple[str, int, str, str]] = None

    def visit_BinOp(self, node: ast.BinOp) -> ast.AST:
        self.generic_visit(node)
        op_type = type(node.op)
        if op_type in BINOP_MUTATIONS:
            self.current_index += 1
            if self.current_index == self.target_index:
                new_op = BINOP_MUTATIONS[op_type]()
                self.applied = (
                    "BinOp",
                    getattr(node, "lineno", 0),
                    op_type.__name__,
                    type(new_op).__name__,
                )
                node.op = new_op
        return node

    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        for idx, cmp_op in enumerate(node.ops):
            op_type = type(cmp_op)
            if op_type in CMP_MUTATIONS:
                self.current_index += 1
                if self.current_index == self.target_index:
                    new_op = CMP_MUTATIONS[op_type]()
                    self.applied = (
                        "Compare",
                        getattr(node, "lineno", 0),
                        op_type.__name__,
                        type(new_op).__name__,
                    )
                    node.ops[idx] = new_op
                    break
        return node

    def visit_Constant(self, node: ast.Constant) -> ast.AST:
        if isinstance(node.value, bool):
            self.current_index += 1
            if self.current_index == self.target_index:
                orig = str(node.value)
                node.value = not node.value
                self.applied = (
                    "BoolConstant",
                    getattr(node, "lineno", 0),
                    orig,
                    str(node.value),
                )
        return node


class MutationEngine:
    """Generates AST mutants and evaluates test suite fault-detection power."""

    @staticmethod
    def discover_mutants(source_code: str, max_mutants: int = 20) -> List[MutantSpec]:
        """Parse Python source and generate up to max_mutants single-site mutants."""
        base_tree = ast.parse(source_code)
        mutants: List[MutantSpec] = []

        for idx in range(max_mutants * 3):
            if len(mutants) >= max_mutants:
                break
            tree_copy = copy.deepcopy(base_tree)
            mutator = _SingleSiteMutator(target_index=idx)
            mutated_tree = mutator.visit(tree_copy)
            if mutator.applied is None:
                break

            ast.fix_missing_locations(mutated_tree)
            op_kind, line_no, orig_name, mut_name = mutator.applied
            mutated_src = ast.unparse(mutated_tree)
            mutants.append(
                MutantSpec(
                    mutant_id=len(mutants) + 1,
                    operator_type=op_kind,
                    line=line_no,
                    original=orig_name,
                    mutated=mut_name,
                    source_code=mutated_src,
                )
            )
        return mutants

    @staticmethod
    def _load_mutated_module(
        source_code: str, module_name: str = "mutated_sut"
    ) -> types.ModuleType:
        """Compile and load a mutated module in an isolated namespace."""
        mod = types.ModuleType(module_name)
        compiled = compile(source_code, f"<{module_name}>", "exec")
        exec(compiled, mod.__dict__)  # nosec B102
        return mod

    @staticmethod
    def run_campaign(
        conn: sqlite3.Connection,
        target_file: Path,
        test_runner: Callable[[types.ModuleType], None],
        max_mutants: int = 15,
    ) -> Dict[str, Any]:
        """Run mutation testing against target_file and persist results."""
        source_code = Path(target_file).read_text(encoding="utf-8")
        mutants = MutationEngine.discover_mutants(source_code, max_mutants=max_mutants)

        killed = 0
        survived = 0
        details: List[Dict[str, Any]] = []

        for spec in mutants:
            try:
                mod = MutationEngine._load_mutated_module(spec.source_code)
                test_runner(mod)
                status = "survived"
                survived += 1
            except Exception:
                status = "killed"
                killed += 1

            details.append(
                {
                    "mutant_id": spec.mutant_id,
                    "operator_type": spec.operator_type,
                    "line": spec.line,
                    "original": spec.original,
                    "mutated": spec.mutated,
                    "status": status,
                }
            )

        total = len(mutants)
        score = round((killed / total) * 100.0, 2) if total > 0 else 0.0

        return MutationRunDAO.record(
            conn=conn,
            target_module=Path(target_file).name,
            total_mutants=total,
            killed_mutants=killed,
            survived_mutants=survived,
            mutation_score=score,
            details=details,
        )
