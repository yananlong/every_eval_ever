# ECI blog post draft

`post.md` is the editable Jekyll post, including its figure markup. `preview.html` is the standalone preview. Download the HTML file and open it in a browser to review the layout, figures and expandable data tables. Fonts load from Google Fonts when available.

After editing `post.md`, regenerate the preview from this directory:

```sh
uv run --no-project python render_preview.py post.md preview.html
```

The preview renderer handles the Markdown and raw HTML used by this draft; it is not a general Jekyll renderer. Review the generated HTML after changes. This is an unpublished research draft; the date and other publication metadata still need review.
