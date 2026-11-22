#!/usr/bin/env python3
"""Build the Giscus comment themes (_includes/giscus/light.css, dark.css).

Giscus renders comments in an iframe on giscus.app and loads its theme from a URL.
The post layout embeds these files and hands Giscus a data: URL
(_includes/theme-init.html: npTheme.comments), so the theme works on localhost and
on the live site alike, with nothing fetched from this site.

The themes set GitHub Primer's colour variables and restyle the widget from
_sass/_tokens.scss, following .claude/design-system.md:
  - one container with one 1px line, 8px radius; no nested outlines
  - tabs and sort buttons as 6px rows, tinted when selected or hovered
  - buttons as pills, ink when primary
  - Geist; 14/20 UI text, 16/24 comment text

Run after changing colour tokens:  python3 scripts/giscus_theme.py
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TOKENS = (ROOT / "_sass/_tokens.scss").read_text()
OUT = ROOT / "_includes/giscus"


def block(src, start):
    i = src.index(start)
    depth, j = 0, src.index("{", i)
    for k in range(j, len(src)):
        depth += {"{": 1, "}": -1}.get(src[k], 0)
        if depth == 0:
            return src[j:k]
    raise ValueError(start)


def tokens(src):
    return dict(re.findall(r"--(np-[a-z0-9-]+):\s*(#[0-9a-fA-F]{3,8})\s*;", src))


LIGHT = tokens(block(TOKENS, ":root {"))
DARK = {**LIGHT, **tokens(block(TOKENS, "@mixin dark-tokens"))}

# GitHub status colours (success, attention, danger) stay GitHub's.
STATUS = {
    "light": {"success-fg": "#1a7f37", "attention-fg": "#9a6700", "attention-muted": "#d4a72c66",
              "attention-subtle": "#fff8c5", "danger-fg": "#d1242f", "danger-muted": "#ff818266",
              "danger-subtle": "#ffebe9"},
    "dark": {"success-fg": "#3fb950", "attention-fg": "#d29922", "attention-muted": "#bb800966",
             "attention-subtle": "#bb800926", "danger-fg": "#f85149", "danger-muted": "#f8514966",
             "danger-subtle": "#f851491a"},
}


def variables(t, name):
    ink, soft, muted, paper = t["np-ink"], t["np-soft"], t["np-muted"], t["np-paper"]
    line, strong, tint = t["np-line"], t["np-line-strong"], t["np-accent-tint"]
    v = {
        # text, surfaces, lines
        "fg-default": ink, "fg-muted": soft, "fg-subtle": muted,
        "canvas-default": paper, "canvas-overlay": paper, "canvas-inset": paper, "canvas-subtle": paper,
        "border-default": line, "border-muted": line, "neutral-muted": line,
        # links and selection: ink, as on the site
        "accent-fg": ink, "accent-emphasis": ink, "accent-muted": line, "accent-subtle": tint,
        # buttons
        "btn-text": ink, "btn-bg": paper, "btn-border": line, "btn-shadow": "0 0 #0000",
        "btn-inset-shadow": "0 0 #0000", "btn-hover-bg": tint, "btn-hover-border": line,
        "btn-active-bg": tint, "btn-active-border": strong, "btn-selected-bg": tint,
        "btn-primary-text": paper, "btn-primary-bg": ink, "btn-primary-border": ink,
        "btn-primary-shadow": "0 0 #0000", "btn-primary-inset-shadow": "0 0 #0000",
        "btn-primary-hover-bg": soft, "btn-primary-hover-border": soft,
        "btn-primary-selected-bg": ink, "btn-primary-selected-shadow": "0 0 #0000",
        "btn-primary-disabled-text": paper, "btn-primary-disabled-bg": muted,
        "btn-primary-disabled-border": muted,
        "action-list-item-default-hover-bg": tint, "segmented-control-bg": tint,
        "segmented-control-button-bg": paper, "segmented-control-button-selected-border": line,
        "primer-shadow-inset": "0 0 #0000", "scale-gray-7": tint, "scale-blue-8": tint,
        "social-reaction-bg-hover": tint, "social-reaction-bg-reacted-hover": tint,
        # code in comments: the site's highlighting colours
        "prettylights-syntax-comment": muted, "prettylights-syntax-constant": t["np-code-name"],
        "prettylights-syntax-entity": t["np-code-name"], "prettylights-syntax-entity-tag": t["np-code-keyword"],
        "prettylights-syntax-keyword": t["np-code-keyword"], "prettylights-syntax-string": t["np-code-string"],
        "prettylights-syntax-variable": t["np-code-text"],
        "prettylights-syntax-storage-modifier-import": t["np-code-text"],
    }
    v.update(STATUS[name])
    return v


COMPONENTS = """
main {
  font-family: "Geist", system-ui, -apple-system, "Segoe UI", sans-serif;
  -webkit-font-smoothing: antialiased;
  font-feature-settings: "calt" 0, "rlig", "ss11";
}
main .gsc-main, main .btn, main .form-control, main .markdown { font-family: inherit; }

/* counts: "2 reactions", "1 comment", "1 reply" */
main .gsc-reactions-count, main .gsc-comments-count, main .gsc-comments-count-separator,
main .gsc-replies-count { font-size: 14px; line-height: 20px; font-weight: 400; }
main .gsc-reactions-count a, main .gsc-comments-count a { font-weight: 500; text-decoration: none; }
main .gsc-left-header em { color: var(--np-soft); }

/* reaction chips: pills on the page colour, tinted on hover */
main .gsc-social-reaction-summary-item { border: 1px solid var(--np-line); background: var(--np-paper); }
main .gsc-social-reaction-summary-item:hover { background: var(--np-tint); }
main .gsc-reactions-popover { border: 1px solid var(--np-line); border-radius: 8px; box-shadow: 0 4px 12px var(--np-shadow); }

/* sort (Oldest / Newest): Giscus's segmented tabs; items as rows, tinted on hover */
main .gsc-right-header .btn { border: 0; border-radius: 6px; padding: 6px 12px; font-size: 14px; line-height: 20px;
  font-weight: 400; color: var(--np-soft); background: transparent; }
main .gsc-right-header .btn:hover { color: var(--np-ink); background: var(--np-tint); }

/* comment box: one container; Write / Preview keep Giscus's tabs */
main .gsc-comment-box { border: 1px solid var(--np-line); border-radius: 8px; background: var(--np-paper); overflow: hidden; }
main .gsc-comment-box:focus-within { border-color: var(--np-line-strong); }
main .gsc-comment-box-tabs { border: 0; border-bottom: 1px solid var(--np-line); background: transparent; padding: 8px 8px 0; }
main .gsc-comment-box-main { padding: 0; }
main .gsc-comment-box-write, main .gsc-comment-box-write:focus-within { border: 0; box-shadow: none; }
main .gsc-comment-box-textarea, main .gsc-comment-box-textarea:focus,
main .gsc-comment-box-textarea-extras, main .gsc-comment-box-preview {
  border: 0; box-shadow: none; background: transparent; }
main .gsc-comment-box-textarea { padding: 12px 16px; font-size: 16px; line-height: 24px; }
main .gsc-comment-box-textarea::placeholder { color: var(--np-soft); }
main .gsc-comment-box-bottom { margin: 0; padding: 8px; border-top: 1px solid var(--np-line); justify-content: flex-end; }

/* buttons: pills, 32px, 14px medium */
main .btn:not(.gsc-right-header .btn) { border-radius: 9999px; padding: 6px 12px; font-size: 14px; line-height: 20px; font-weight: 500; }

/* comments: one container each, replies separated by a line, no inset fill */
main .gsc-comment > div { border: 1px solid var(--np-line); border-radius: 8px; background: var(--np-paper); }
main .gsc-replies { border-top: 1px solid var(--np-line); background: var(--np-paper); }
main .gsc-comment-content, main .gsc-reply-content { font-size: 16px; line-height: 24px; }
main .gsc-comment-author .link-primary, main .gsc-reply-author .link-primary { font-weight: 500; }
main .link-secondary, main time { color: var(--np-soft); text-decoration: none; }
main .color-box-border-info { border-color: var(--np-line); color: var(--np-soft); }
main .gsc-tl-line { border-color: var(--np-line); }
"""


def minify(css):
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    css = re.sub(r"\s+", " ", css)
    return re.sub(r"\s*([{};:,>])\s*", r"\1", css).replace(";}", "}").strip()


def build(name, t):
    own = {"np-ink": t["np-ink"], "np-soft": t["np-soft"], "np-paper": t["np-paper"], "np-line": t["np-line"],
           "np-line-strong": t["np-line-strong"], "np-tint": t["np-accent-tint"],
           "np-shadow": "rgba(0,0,0,%s)" % ("0.6" if name == "dark" else "0.08")}
    decls = ["color-scheme:%s" % name]
    decls += ["--%s:%s" % (k, v) for k, v in own.items()]
    decls += ["--color-%s:%s" % (k, v) for k, v in variables(t, name).items()]
    css = ('@import url("https://fonts.googleapis.com/css2?family=Geist:wght@100..900&display=swap");'
           "main{" + ";".join(decls) + "}" + minify(COMPONENTS))
    OUT.mkdir(exist_ok=True)
    (OUT / ("%s.css" % name)).write_text(css + "\n")
    return len(css)


sizes = {name: build(name, t) for name, t in (("light", LIGHT), ("dark", DARK))}
print("wrote _includes/giscus/light.css (%d bytes), dark.css (%d bytes)" % (sizes["light"], sizes["dark"]))
