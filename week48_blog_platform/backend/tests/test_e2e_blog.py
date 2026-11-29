"""Comprehensive end-to-end integration, concurrency, and consistency tests."""

import xml.etree.ElementTree as ET  # nosec B405
from concurrent.futures import ThreadPoolExecutor


def _auth_header(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


def _login_admin(client) -> str:
    res = client.post(
        "/api/auth/login",
        json={"username": "admin", "password": "AdminPassword123!"},
    )
    assert res.status_code == 200
    return res.get_json()["data"]["token"]


def test_full_author_lifecycle_e2e(client) -> None:
    """Verify full lifecycle: Register, Draft, Edit, Publish, SEO, Search, Mod."""
    reg_res = client.post(
        "/api/auth/register",
        json={
            "username": "e2e_writer",
            "email": "e2e_writer@example.com",
            "password": "E2ePassword123!",
            "display_name": "E2E Writer",
        },
    )
    assert reg_res.status_code == 201
    author_token = reg_res.get_json()["data"]["token"]

    # 1. Create draft
    draft_res = client.post(
        "/api/posts",
        headers=_auth_header(author_token),
        json={
            "title": "Distributed Consensus with Raft",
            "body_markdown": (
                "# Introduction\n\nInitial draft notes on leader election."
            ),
            "status": "draft",
        },
    )
    assert draft_res.status_code == 201
    draft = draft_res.get_json()["data"]["post"]
    slug = draft["slug"]
    post_id = draft["id"]
    assert draft["status"] == "draft"

    # Draft must not be visible publicly
    assert client.get(f"/api/posts/{slug}").status_code == 404

    # 2. Edit draft & add tags + SEO metadata
    edit_res = client.put(
        f"/api/posts/{slug}",
        headers=_auth_header(author_token),
        json={
            "title": "Distributed Consensus with Raft in Production",
            "body_markdown": (
                "# Raft Consensus\n\n"
                "Leader election and log replication ensure **linearizable** state."
            ),
            "tags": ["Distributed Systems", "Consensus", "Architecture"],
            "seo_title": "Raft Consensus Guide",
            "seo_description": (
                "Practical guide to Raft leader election and replication."
            ),
        },
    )
    assert edit_res.status_code == 200
    edited = edit_res.get_json()["data"]["post"]
    assert len(edited["tags"]) == 3

    # 3. Publish post
    pub_res = client.post(
        f"/api/posts/{slug}/publish",
        headers=_auth_header(author_token),
    )
    assert pub_res.status_code == 200
    assert pub_res.get_json()["data"]["post"]["status"] == "published"

    # 4. Verify SEO metadata endpoint
    seo_res = client.get(f"/api/seo/post/{slug}")
    assert seo_res.status_code == 200
    seo_data = seo_res.get_json()["data"]
    assert "Distributed Consensus with Raft" in seo_data["meta_tags"]["title"]
    assert seo_data["json_ld"]["@type"] == "BlogPosting"

    # 5. Verify BM25 Search finds the published article
    search_res = client.get("/api/search?q=linearizable+replication")
    assert search_res.status_code == 200
    slugs = [item["post"]["slug"] for item in search_res.get_json()["data"]["results"]]
    assert slug in slugs

    # 6. Submit visitor comment
    comment_res = client.post(
        f"/api/posts/{slug}/comments",
        json={
            "author_name": "Curious Reader",
            "author_email": "reader@example.com",
            "body": "Great explanation of Raft log replication!",
        },
        environ_base={"REMOTE_ADDR": "10.10.10.21"},
    )
    assert comment_res.status_code == 201
    comment_id = comment_res.get_json()["data"]["comment"]["id"]

    # 7. Admin moderates comment -> approved
    admin_token = _login_admin(client)
    mod_res = client.put(
        f"/api/comments/{comment_id}/moderate",
        headers=_auth_header(admin_token),
        json={"status": "approved"},
    )
    assert mod_res.status_code == 200
    assert mod_res.get_json()["data"]["comment"]["status"] == "approved"

    # 8. Verify approved comment appears in public threaded comments
    thread_res = client.get(f"/api/posts/{slug}/comments")
    assert thread_res.status_code == 200
    comments = thread_res.get_json()["data"]["comments"]
    assert len(comments) == 1
    assert comments[0]["id"] == comment_id

    # 9. View public post (records analytics) and check analytics endpoint
    for visitor in ("v1", "v2"):
        view_res = client.get(
            f"/api/posts/{slug}",
            headers={"X-Visitor-Hash": visitor},
        )
        assert view_res.status_code == 200

    analytics_res = client.get(
        f"/api/analytics/posts/{post_id}",
        headers=_auth_header(admin_token),
    )
    assert analytics_res.status_code == 200
    metrics = analytics_res.get_json()["data"]
    assert metrics["view_count"] >= 2
    assert metrics["unique_visitors"] >= 2
    assert metrics["approved_comments"] == 1


def test_concurrent_bm25_search_stress(app) -> None:
    """Execute 25 parallel BM25 search queries concurrently under SQLite WAL."""
    queries = [
        "python",
        "bm25",
        "search",
        "architecture",
        "seo",
        "flask",
        "sqlite",
        "ranking",
        "blog",
        "microservices",
    ]

    def _run_query(idx: int) -> tuple[int, dict]:
        term = queries[idx % len(queries)]
        local_client = app.test_client()
        resp = local_client.get(f"/api/search?q={term}")
        return resp.status_code, resp.get_json()

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(_run_query, range(25)))

    assert len(outcomes) == 25
    for status_code, body in outcomes:
        assert status_code == 200
        assert body["status"] == "success"
        assert isinstance(body["data"]["results"], list)


def test_comment_rate_limiting_under_rapid_load(client) -> None:
    """Verify comment rate limiting blocks the 6th rapid submission from one IP."""
    admin_token = _login_admin(client)
    post_res = client.post(
        "/api/posts",
        headers=_auth_header(admin_token),
        json={
            "title": "Rate Limit Stress Post",
            "body_markdown": "Testing rapid comment submissions.",
            "status": "published",
        },
    )
    assert post_res.status_code == 201
    slug = post_res.get_json()["data"]["post"]["slug"]

    for i in range(5):
        res = client.post(
            f"/api/posts/{slug}/comments",
            json={
                "author_name": f"Visitor {i}",
                "author_email": f"v{i}@example.com",
                "body": f"Valid comment #{i}",
            },
            environ_base={"REMOTE_ADDR": "192.168.55.99"},
        )
        assert res.status_code == 201

    blocked = client.post(
        f"/api/posts/{slug}/comments",
        json={
            "author_name": "Spammer",
            "author_email": "spam@example.com",
            "body": "6th comment should be rate limited",
        },
        environ_base={"REMOTE_ADDR": "192.168.55.99"},
    )
    assert blocked.status_code == 429
    assert blocked.get_json()["status"] == "error"


def test_sitemap_and_rss_inventory_consistency(client) -> None:
    """Verify sitemap.xml and rss.xml stay synchronized with published posts."""
    admin_token = _login_admin(client)
    create_res = client.post(
        "/api/posts",
        headers=_auth_header(admin_token),
        json={
            "title": "Inventory Sync Verification Post",
            "body_markdown": "Validating sitemap and RSS feed inventory.",
            "status": "published",
        },
    )
    assert create_res.status_code == 201
    slug = create_res.get_json()["data"]["post"]["slug"]

    sitemap_res = client.get("/sitemap.xml")
    assert sitemap_res.status_code == 200
    sitemap_xml = sitemap_res.get_data(as_text=True)
    ET.fromstring(sitemap_xml)  # nosec B314
    assert slug in sitemap_xml

    rss_res = client.get("/rss.xml")
    assert rss_res.status_code == 200
    rss_xml = rss_res.get_data(as_text=True)
    ET.fromstring(rss_xml)  # nosec B314
    assert "Inventory Sync Verification Post" in rss_xml

    # Delete post -> must disappear from both feeds
    del_res = client.delete(
        f"/api/posts/{slug}",
        headers=_auth_header(admin_token),
    )
    assert del_res.status_code == 200

    assert slug not in client.get("/sitemap.xml").get_data(as_text=True)
    assert "Inventory Sync Verification Post" not in client.get("/rss.xml").get_data(
        as_text=True
    )


def test_search_index_consistency_across_crud_cycles(client) -> None:
    """Verify BM25 index reflects rapid create, update, and delete mutations."""
    admin_token = _login_admin(client)

    # Create and publish with unique token 'xylophone'
    res = client.post(
        "/api/posts",
        headers=_auth_header(admin_token),
        json={
            "title": "Xylophone Telemetry Pipeline",
            "body_markdown": "Streaming xylophone metrics into SQLite.",
            "status": "published",
        },
    )
    assert res.status_code == 201
    slug = res.get_json()["data"]["post"]["slug"]

    hit_1 = client.get("/api/search?q=xylophone").get_json()["data"]["results"]
    assert any(item["post"]["slug"] == slug for item in hit_1)

    # Update to replace 'xylophone' with 'marimba'
    upd = client.put(
        f"/api/posts/{slug}",
        headers=_auth_header(admin_token),
        json={
            "title": "Marimba Telemetry Pipeline",
            "body_markdown": "Streaming marimba metrics into SQLite.",
        },
    )
    assert upd.status_code == 200

    hit_old = client.get("/api/search?q=xylophone").get_json()["data"]["results"]
    assert not any(item["post"]["slug"] == slug for item in hit_old)

    hit_new = client.get("/api/search?q=marimba").get_json()["data"]["results"]
    assert any(item["post"]["slug"] == slug for item in hit_new)

    # Delete post -> 'marimba' no longer matches
    assert (
        client.delete(
            f"/api/posts/{slug}", headers=_auth_header(admin_token)
        ).status_code
        == 200
    )
    hit_after_del = client.get("/api/search?q=marimba").get_json()["data"]["results"]
    assert not any(item["post"]["slug"] == slug for item in hit_after_del)
