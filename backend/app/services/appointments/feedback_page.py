"""Mobile page for a private feedback link. It does not show who the visit was for."""

from __future__ import annotations

from html import escape


def render_feedback_page(*, error: str | None = None) -> str:
    error_html = ""
    if error:
        error_html = f'<p class="error" role="alert">{escape(error)}</p>'
    return _document(
        "Visit feedback",
        f"""
        <h1>How was your visit?</h1>
        <p class="lead">Your rating is private to the clinic. It is not posted publicly.</p>
        {error_html}
        <form method="post">
          <fieldset>
            <legend>Rating</legend>
            <div class="ratings">
              {"".join(_rating_choice(number) for number in range(1, 6))}
            </div>
          </fieldset>
          <label for="comments">Anything you would like to add? <span>Optional</span></label>
          <textarea id="comments" name="comments" maxlength="2000" rows="5"></textarea>
          <button type="submit">Send feedback</button>
        </form>
        """,
    )


def render_feedback_message(*, title: str, body: str) -> str:
    return _document(
        title,
        f"<h1>{escape(title)}</h1><p class=\"lead\">{escape(body)}</p>",
    )


def _rating_choice(number: int) -> str:
    return (
        f'<label class="choice"><input type="radio" name="rating" value="{number}" required> '
        f"<span>{number}</span></label>"
    )


def _document(title: str, body: str) -> str:
    safe_title = escape(title)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="referrer" content="no-referrer">
  <meta name="robots" content="noindex">
  <title>{safe_title}</title>
  <style>
    :root {{ color-scheme: light; }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: Georgia, "Iowan Old Style", "Palatino Linotype", serif;
      background: #f4f0e8;
      color: #1c1917;
    }}
    main {{
      max-width: 28rem;
      margin: 0 auto;
      padding: 1.5rem 1.25rem 3rem;
    }}
    h1 {{
      font-size: 1.8rem;
      font-weight: 500;
      line-height: 1.2;
      margin: 0 0 0.75rem;
    }}
    .lead {{ margin: 0 0 1.25rem; line-height: 1.45; }}
    .error {{
      background: #fde8e4;
      color: #7a2e24;
      border-radius: 0.75rem;
      padding: 0.75rem 1rem;
      margin: 0 0 1rem;
    }}
    fieldset {{
      border: 0;
      margin: 0 0 1.25rem;
      padding: 0;
    }}
    legend {{
      font-size: 1rem;
      margin-bottom: 0.75rem;
    }}
    .ratings {{
      display: grid;
      grid-template-columns: repeat(5, minmax(0, 1fr));
      gap: 0.5rem;
    }}
    .choice {{
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 0.35rem;
      min-height: 4.5rem;
      justify-content: center;
      border: 1px solid #d6d0c4;
      border-radius: 0.9rem;
      background: #fff;
      font-size: 1.25rem;
    }}
    .choice input {{ width: 1.1rem; height: 1.1rem; }}
    label[for="comments"] {{ display: block; margin-bottom: 0.5rem; }}
    label[for="comments"] span {{ color: #57534e; }}
    textarea {{
      width: 100%;
      font: 1rem/1.4 Georgia, serif;
      padding: 0.75rem;
      border-radius: 0.75rem;
      border: 1px solid #d6d0c4;
      background: #fff;
      margin-bottom: 1rem;
    }}
    button {{
      width: 100%;
      min-height: 3rem;
      border: 0;
      border-radius: 999px;
      background: #1f3d36;
      color: #f8f5ef;
      font: 1rem/1 Georgia, serif;
    }}
  </style>
</head>
<body>
  <main>{body}</main>
</body>
</html>
"""
