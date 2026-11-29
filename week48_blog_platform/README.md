# PulsePress - Full-Featured Technical Blog Platform (Week 48)

PulsePress is a production-grade technical blogging platform built with Flask, SQLite (WAL mode), custom BM25 full-text search, automated SEO metadata/feeds, threaded comment moderation, and a modular zero-build ES6 single-page frontend.

---

## 1. Architectural Overview

```
+-------------------------------------------------------------------+
|                   PulsePress System Architecture                  |
|                                                                   |
|  Frontend (ES6 Modules + Responsive CSS)                          |
|  - PostList, TagCloud, BlogReader (Sticky TOC), SearchView,       |
|    CommentWidget, AuthorDashboard (Split-Pane Markdown Editor)    |
|                                |                                  |
|                                v                                  |
|  REST API Gateway (Flask Blueprints + HS256 JWT + RBAC)           |
|  - /api/auth/*     /api/posts/*     /api/search/*                 |
|  - /api/tags/*     /api/comments/*  /api/analytics/*              |
|  - /sitemap.xml    /rss.xml         /atom.xml       /robots.txt   |
|                                |                                  |
|                                v                                  |
|  Domain Engines & Data Access Layer (SQLite WAL)                  |
|  - MarkdownEngine (Pygments, TOC, Reading Time)                   |
|  - SearchEngine (Porter Stemmer + BM25 Inverted Index)            |
|  - SEOEngine (Open Graph, Twitter Cards, Schema.org JSON-LD)      |
|  - TagService (Jaccard Related Posts, Weighted Tag Cloud)         |
|  - CommentService (XSS Escaping, SHA-256 IP Rate Limit, Mod Queue)|
+-------------------------------------------------------------------+
```

### Directory Structure

- `backend/app/config/`: Environment-driven `Config` settings (`settings.py`).
- `backend/app/db/`: SQLite WAL connection factory (`connection.py`), schema DDL (`schema.py`), and initial seed data (`seed.py`).
- `backend/app/models/`: Data Access Objects (`PostDAO`, `UserDAO`, `TagDAO`, `CommentDAO`, `SearchEntryDAO`, `AnalyticsDAO`).
- `backend/app/content/`: `MarkdownEngine` with fenced code highlighting, heading anchors, TOC extraction, and reading time calculation.
- `backend/app/seo/`: `SEOEngine`, `SitemapGenerator`, `RSSFeedGenerator`, and `RobotsGenerator`.
- `backend/app/services/`: `AuthService`, `SearchEngine`, `PorterStemmer`, `SlugService`, `TagService`, and `CommentService`.
- `backend/app/routes/`: Nine Flask blueprints wired in `app/__init__.py`.
- `frontend/`: Modular ES6 SPA (`public/index.html`, `src/ui/*.js`, `src/assets/*.css`).

---

## 2. Database Schema (SQLite WAL)

| Table | Purpose | Key Columns |
| :--- | :--- | :--- |
| `users` | Author and admin accounts | `id`, `username`, `email`, `password_hash`, `role`, `display_name` |
| `posts` | Articles, rendered HTML, TOC, SEO metadata | `id`, `author_id`, `title`, `slug`, `body_markdown`, `body_html`, `toc_json`, `status`, `seo_title`, `seo_description`, `published_at` |
| `tags` | Normalized taxonomy tags | `id`, `name`, `slug`, `description` |
| `post_tags` | Many-to-many post-tag join table | `post_id`, `tag_id` |
| `comments` | Threaded visitor comments & moderation state | `id`, `post_id`, `parent_id`, `author_name`, `author_email`, `author_ip_hash`, `body`, `status` |
| `search_index` | Inverted index postings for BM25 ranking | `id`, `post_id`, `term`, `tf`, `positions_json` |
| `analytics` | Page view and unique visitor telemetry | `id`, `post_id`, `visitor_hash`, `viewed_at` |

---

## 3. REST API Reference

### Authentication
- `POST /api/auth/register` — Register a new `author` account and return a JWT Bearer token.
- `POST /api/auth/login` — Authenticate by username or email and return a JWT Bearer token.
- `GET /api/auth/me` — Return the authenticated user profile (`Authorization: Bearer <token>`).

### Posts
- `GET /api/posts` — List paginated posts (`page`, `page_size`, `tag`, `status`, `order_by`).
- `GET /api/posts/<slug>` — Retrieve a published post with rendered HTML, TOC, view count, and Jaccard-ranked related posts.
- `POST /api/posts` — Create a draft or published post (`author` / `admin`).
- `PUT /api/posts/<slug>` — Update post content, tags, or SEO metadata (owner or `admin`).
- `POST /api/posts/<slug>/publish` — Publish a draft and update the BM25 search index.
- `DELETE /api/posts/<slug>` — Delete a post and purge its search index entries.

### Search & Taxonomy
- `GET /api/search?q=<query>&tags=<slug1,slug2>&page=1` — Ranked BM25 full-text search with snippet highlighting.
- `GET /api/search/autocomplete?q=<prefix>` — Prefix-matched term suggestions.
- `GET /api/tags` — Weighted tag cloud with normalized `font_size` (`rem`) and post counts.
- `GET /api/tags/<slug>/posts` — Paginated published posts for a tag slug.

### Comments & Analytics
- `GET /api/posts/<slug>/comments` — Approved threaded comment tree with Gravatar URLs (emails/IPs redacted).
- `POST /api/posts/<slug>/comments` — Submit a comment or reply (rate-limited to 5 per 10 minutes per IP hash).
- `GET /api/comments/queue` — List moderation queue (`admin` only).
- `PUT /api/comments/<id>/moderate` — Transition comment status (`approved`, `rejected`, `flagged`; `admin` only).
- `GET /api/analytics/posts/<id>` — Post view count and unique visitor metrics (`admin` / `author`).
- `GET /api/analytics/top` — Top-performing published posts by view count.

---

## 4. SEO & Syndication Guide

- **Dynamic XML Sitemap (`/sitemap.xml`):** Automatically lists home, tag archives, and all published articles with `<lastmod>`, `<changefreq>`, and `<priority>`.
- **RSS 2.0 & Atom Feeds (`/rss.xml`, `/feed.xml`, `/atom.xml`):** Serves full-content syndication feeds for recent published articles.
- **Robots & Meta API (`/robots.txt`, `/api/seo/site`, `/api/seo/post/<slug>`):** Generates canonical URLs, Open Graph tags, Twitter Cards, and Schema.org `BlogPosting` JSON-LD blocks.

---

## 5. Running & Testing

```bash
cd week48_blog_platform/backend
python -m pytest -v --cov=app --cov-report=term-missing
python -m flake8 --config=.flake8 app tests
python -m black --check app tests
python -m isort --check --profile black app tests
python -m bandit -r app
```
