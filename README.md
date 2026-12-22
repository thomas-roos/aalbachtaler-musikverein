# Aalbachtaler-Musikverein

Static copy of [www.aalbachtaler-musikverein.de](https://www.aalbachtaler-musikverein.de/)
(WordPress, theme Twenty Seventeen) built with [Hugo](https://gohugo.io/) and hosted on GitHub Pages.
The pages, menu, theme and the Facebook feed on the News page look and work as on the WordPress site.

## Layout

| Path | What |
| --- | --- |
| `content/**.html` | Page bodies, as WordPress rendered them. Edit these to change a page. |
| `hugo.toml` | Site title, top menu, front page panels, header image |
| `layouts/` | Templates reproducing the Twenty Seventeen markup |
| `data/facebook.json`, `static/feed/` | Facebook feed and its images (updated by the workflow) |
| `static/wp-content/`, `static/wp-includes/` | Theme, plugin and upload files at their WordPress paths |
| `tools/import_wordpress.py` | Importer that produced `content/` and `static/` from the WordPress site |
| `tools/fetch_facebook.py` | Feed updater |
| `.github/workflows/pages.yml` | Feed update, build and deploy |

## Local preview

    hugo server

## Feeds

The workflow `.github/workflows/pages.yml` runs on every push to `main`, daily at 04:17 UTC,
by hand (Actions → "Build and deploy" → "Run workflow") or by

    gh api repos/<owner>/<repo>/dispatches -f event_type=update-feeds

It fetches the latest posts of the Facebook page, commits `data/facebook.json` and the images
when they changed, builds the site and deploys it to GitHub Pages.

- **Facebook**: needs a Page access token as repository secret `FB_PAGE_TOKEN`
  (Settings → Secrets and variables → Actions). Without it the committed feed stays online.
  1. Create an app at <https://developers.facebook.com/> (type "Business").
  2. In the Graph API Explorer pick the app, add the permissions `pages_show_list`,
     `pages_read_engagement` and `pages_read_user_content`, generate a user token and
     choose the page.
  3. Exchange it for a long-lived user token
     (`GET /oauth/access_token?grant_type=fb_exchange_token&client_id=<app-id>&client_secret=<app-secret>&fb_exchange_token=<token>`),
     then call `GET /me/accounts` with it: the `access_token` of the page there does not expire.
  4. Store that page token as `FB_PAGE_TOKEN`. Optional variable `FB_PAGE_ID`
     (default: the page the token belongs to).
- **Termine**: the Google calendar is embedded live, so it needs no update.

## GitHub Pages and the domain

Settings → Pages → Source: "GitHub Actions". The site is then at
`https://<owner>.github.io/<repo>/`; all links are relative to that base.

To serve it at www.aalbachtaler-musikverein.de: Settings → Pages → Custom domain
`www.aalbachtaler-musikverein.de`, then at the DNS provider a `CNAME` record
`www` → `<owner>.github.io` (and for the bare domain the GitHub Pages `A` records).

## Not 1:1

- `FestschriftAMV2019.pdf` (113 MB) is over GitHub's 100 MB file limit and is still linked on the
  old server (`EXTERNAL` in `tools/import_wordpress.py`). Move it (e.g. to a GitHub release asset)
  before the WordPress server is switched off.
- The footer links to "Impressum & Datenschutz" instead of "Stolz präsentiert von WordPress".
- The privacy statement describes the WordPress hosting; review it for GitHub Pages.
- Posts imported from WordPress only have the relative time the plugin showed ("2 Monate zuvor");
  the first run with a Facebook token replaces them with dated posts.
