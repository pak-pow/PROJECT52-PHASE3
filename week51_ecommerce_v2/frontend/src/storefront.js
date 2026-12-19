import { apiRequest, escapeHtml, formatCurrency, getToken } from "./api.js";

function stockBadge(product) {
  const available = Number(product.available_stock || 0);
  const threshold = Number(product.low_stock_threshold || 5);
  if (available <= 0) {
    return '<span class="badge badge-out">Out of Stock</span>';
  }
  if (available <= threshold) {
    return `<span class="badge badge-low">Low Stock (${available})</span>`;
  }
  return `<span class="badge badge-ok">In Stock (${available})</span>`;
}

export async function renderStorefront(root, ctx) {
  root.innerHTML = `
    <section class="stack">
      <div class="toolbar">
        <input class="input" id="catalogSearch" type="search" placeholder="Search products or SKU..." style="flex: 1; min-width: 220px;">
        <select class="select" id="catalogCategory">
          <option value="">All Categories</option>
          <option value="Peripherals">Peripherals</option>
          <option value="Displays">Displays</option>
          <option value="Storage">Storage</option>
          <option value="Audio">Audio</option>
          <option value="Accessories">Accessories</option>
        </select>
        <button class="btn" id="catalogRefreshBtn" type="button">Refresh</button>
      </div>
      <div class="product-grid" id="productGrid">
        <p>Loading catalog...</p>
      </div>
    </section>
  `;

  const searchInput = root.querySelector("#catalogSearch");
  const categorySelect = root.querySelector("#catalogCategory");
  const grid = root.querySelector("#productGrid");

  async function loadProducts() {
    const params = new URLSearchParams();
    if (searchInput.value.trim()) {
      params.set("search", searchInput.value.trim());
    }
    if (categorySelect.value) {
      params.set("category", categorySelect.value);
    }
    try {
      const qs = params.toString() ? `?${params.toString()}` : "";
      const data = await apiRequest(`/api/products${qs}`);
      const products = data.products || [];
      if (!products.length) {
        grid.innerHTML = '<div class="card">No matching products found.</div>';
        return;
      }

      grid.innerHTML = products
        .map(
          (p) => `
          <article class="card product-card">
            <div>
              <div class="product-meta">
                <span>${escapeHtml(p.sku)}</span>
                <span>${escapeHtml(p.category)}</span>
              </div>
              <h3 class="product-title">${escapeHtml(p.name)}</h3>
              <p class="product-desc">${escapeHtml(p.description)}</p>
            </div>
            <div>
              <div class="row">${stockBadge(p)}</div>
              <div class="product-footer">
                <span class="price">${formatCurrency(p.price)}</span>
                <button
                  class="btn btn-primary btn-sm add-cart-btn"
                  data-id="${p.id}"
                  ${Number(p.available_stock) <= 0 ? "disabled" : ""}
                >
                  Add to Cart
                </button>
              </div>
            </div>
          </article>
        `
        )
        .join("");

      grid.querySelectorAll(".add-cart-btn").forEach((btn) => {
        btn.addEventListener("click", async () => {
          if (!getToken()) {
            ctx.openAuthModal("login");
            ctx.showToast("Please sign in to add items to your cart.");
            return;
          }
          try {
            await apiRequest("/api/cart", {
              method: "POST",
              body: JSON.stringify({
                product_id: Number(btn.dataset.id),
                quantity: 1,
              }),
            });
            await ctx.refreshCartBadge();
            ctx.showToast("Added item to cart.", "success");
          } catch (err) {
            ctx.showToast(err.message, "error");
          }
        });
      });
    } catch (err) {
      grid.innerHTML = `<div class="card">${escapeHtml(err.message)}</div>`;
    }
  }

  let debounceId = null;
  searchInput.addEventListener("input", () => {
    clearTimeout(debounceId);
    debounceId = setTimeout(loadProducts, 220);
  });
  categorySelect.addEventListener("change", loadProducts);
  root.querySelector("#catalogRefreshBtn").addEventListener("click", loadProducts);

  await loadProducts();
}
