import json
import logging
import re
import smtplib
from datetime import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr, make_msgid
from html import escape
from pathlib import Path

from wlh_agent.config import Settings, load_settings

logger = logging.getLogger(__name__)

# Allow running from src/ or project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
EMAIL_FILE = OUTPUT_DIR / "generated_emails.json"
RECIPIENTS_FILE = PROJECT_ROOT / "recipients.json"

_SECTION_TITLES = (
    "What You Will Learn Today",
    "Why It Matters",
    "Core Concept",
    "Real-world Example",
    "Key Takeaways",
    "Try It Yourself",
    "Test Yourself",
    "Further Reading",
    "What Is Next Tomorrow",
    "What You Have Accomplished",
)

_SECTION_ACCENTS = {
    "What You Will Learn Today": "#2563eb",
    "Why It Matters": "#7c3aed",
    "Core Concept": "#0f766e",
    "Real-world Example": "#0891b2",
    "Key Takeaways": "#059669",
    "Try It Yourself": "#d97706",
    "Test Yourself": "#9333ea",
    "Further Reading": "#4f46e5",
    "What Is Next Tomorrow": "#1e3a5f",
    "What You Have Accomplished": "#1e3a5f",
}

_URL_RE = re.compile(r"https?://[^\s<>\"']+")
_READING_LINE_RE = re.compile(r"^-\s*(.+?)\s*[—\-]\s*(https?://\S+)\s*$")
_MCQ_OPTION_RE = re.compile(r"^([ABCD])[\.\)]\s*(.+)$", re.IGNORECASE)
_MCQ_ANSWER_LINE_RE = re.compile(r"^(\d+)\.\s*(.+)$")
_MCQ_ANSWER_INLINE_RE = re.compile(r"^Answer:\s*(.+)$", re.IGNORECASE)
_MCQ_NUMBERED_LINE_RE = re.compile(r"^(\d+)\.\s*(.*)$")
_MCQ_EMPTY_QUESTION_FALLBACK = "Choose the best answer:"


def _split_quiz_and_answers(quiz_text: str) -> tuple[str, str]:
    match = re.search(
        r"(?:^|\n)(Answers?(?:\s+Key)?):\s*\n",
        quiz_text,
        re.IGNORECASE,
    )
    if match:
        return quiz_text[: match.start()].strip(), quiz_text[match.end() :].strip()
    return quiz_text.strip(), ""


def _parse_answer_key(answers_text: str) -> dict[str, str]:
    answer_map: dict[str, str] = {}
    for raw_line in answers_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _MCQ_ANSWER_LINE_RE.match(line)
        if match:
            answer_map[match.group(1)] = match.group(2).strip()
    return answer_map


def load_recipient_config() -> dict[str, list[str]]:
    """Load TO/CC lists from recipients.json (array or {to, cc} object)."""
    if not RECIPIENTS_FILE.exists():
        raise FileNotFoundError(f"recipients.json not found at {RECIPIENTS_FILE}")
    with open(RECIPIENTS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)

    if isinstance(data, list):
        return {"to": data, "cc": []}

    if isinstance(data, dict):
        to_list = data.get("to") or data.get("recipients") or []
        cc_list = data.get("cc") or []
        if not isinstance(to_list, list) or not isinstance(cc_list, list):
            raise ValueError("recipients.json 'to' and 'cc' must be arrays")
        return {"to": to_list, "cc": cc_list}

    raise ValueError("recipients.json must be an array or {to, cc} object")


def load_recipients() -> list[str]:
    return load_recipient_config()["to"]


def load_cc_recipients() -> list[str]:
    return load_recipient_config()["cc"]


def load_emails() -> list[dict]:
    if not EMAIL_FILE.exists():
        raise FileNotFoundError(f"generated_emails.json not found at {EMAIL_FILE}")
    with open(EMAIL_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def get_email_for_today() -> dict | None:
    emails = load_emails()
    weekday = datetime.now().weekday()  # Monday=0 … Friday=4
    if weekday > 4:
        return None
    if weekday < len(emails):
        return emails[weekday]
    return None


def get_email_for_day(day_index: int) -> dict | None:
    """Return email at 0-based day_index from the list."""
    emails = load_emails()
    if 0 <= day_index < len(emails):
        return emails[day_index]
    return None


def _strip_subject_from_body(content: str) -> str:
    """Remove generated Subject line from the email body if present."""
    text = content.replace("\r\n", "\n").replace("\r", "\n").strip()
    lines = text.split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    if lines and re.match(r"^\s*subject\s*:", lines[0], flags=re.IGNORECASE):
        lines.pop(0)
        while lines and not lines[0].strip():
            lines.pop(0)
    return "\n".join(lines).strip()


def _linkify(text: str) -> str:
    """Escape text and wrap bare URLs in anchor tags."""
    escaped = escape(text)

    def _replace(match: re.Match[str]) -> str:
        url = match.group(0).rstrip(".,;)")
        return (
            f'<a href="{escape(url)}" style="color:#2563eb;text-decoration:none;'
            f'font-weight:600;">{escape(url)}</a>'
        )

    return _URL_RE.sub(_replace, escaped)


def _parse_email_sections(content: str) -> list[dict]:
    """Split plain-text email body into structured sections."""
    sections: list[dict] = []
    current: dict | None = None
    in_list = False

    for raw_line in content.split("\n"):
        line = raw_line.strip()

        if not line:
            in_list = False
            continue

        if line in _SECTION_TITLES:
            if current:
                sections.append(current)
            current = {"title": line, "paragraphs": [], "bullets": []}
            in_list = False
            continue

        if current is None:
            current = {"title": "", "paragraphs": [], "bullets": []}

        if line.startswith("- "):
            current["bullets"].append(line[2:].strip())
            in_list = True
            continue

        if in_list:
            in_list = False
        current["paragraphs"].append(line)

    if current:
        sections.append(current)
    return sections


def _parse_mcq_blocks(quiz_text: str) -> list[dict]:
    """Parse Test Yourself plain text into structured MCQ blocks."""
    text = quiz_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not text:
        return []

    questions_text, answers_text = _split_quiz_and_answers(text)
    answer_map = _parse_answer_key(answers_text)

    blocks = re.split(r"\n(?=\d+\.)", questions_text)
    mcqs: list[dict] = []

    for block in blocks:
        block = block.strip()
        if not block:
            continue

        block_lines = [ln.strip() for ln in block.split("\n") if ln.strip()]
        if not block_lines:
            continue

        match = _MCQ_NUMBERED_LINE_RE.match(block_lines[0])
        if not match:
            continue

        number = match.group(1)
        lines: list[str] = []
        if match.group(2).strip():
            lines.append(match.group(2).strip())
        lines.extend(block_lines[1:])

        question_parts: list[str] = []
        options: list[dict] = []
        answer = answer_map.get(number, "")

        if lines and not _MCQ_OPTION_RE.match(lines[0]):
            question_parts.append(lines[0])
            lines = lines[1:]

        for line in lines:
            opt_match = _MCQ_OPTION_RE.match(line)
            if opt_match:
                options.append(
                    {
                        "letter": opt_match.group(1).upper(),
                        "text": opt_match.group(2),
                    }
                )
                continue

            ans_match = _MCQ_ANSWER_INLINE_RE.match(line)
            if ans_match:
                if not answer:
                    answer = ans_match.group(1).strip()
                continue

            if not options and not answer:
                question_parts.append(line)

        question = " ".join(question_parts).strip()
        if not question and options:
            question = _MCQ_EMPTY_QUESTION_FALLBACK

        if question or options:
            mcqs.append(
                {
                    "number": number,
                    "question": question,
                    "options": options,
                    "answer": answer,
                }
            )

    return mcqs


def _render_mcq_block(mcq: dict, accent: str) -> str:
    """Render one MCQ question and options (answers rendered separately at end)."""
    options_html = "".join(
        '<tr><td style="padding:2px 0 2px 14px;font-size:14px;line-height:1.5;color:#475569;">'
        f'<span style="font-weight:600;color:{accent};">{escape(opt["letter"])})</span> '
        f"{_linkify(opt['text'])}"
        "</td></tr>"
        for opt in mcq.get("options", [])
    )

    question = mcq.get("question", "")
    number = mcq.get("number", "")

    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        'style="margin-bottom:16px;">'
        "<tr><td>"
        f'<p style="margin:0 0 8px;font-size:15px;line-height:1.55;font-weight:600;color:#1e293b;">'
        f"{escape(number)}. {_linkify(question)}"
        "</p>"
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
        f"{options_html}"
        "</table></td></tr></table>"
    )


def _render_answer_key(mcqs: list[dict], accent: str) -> str:
    """Render grouped answers at the bottom of the quiz section."""
    answers = [(mcq["number"], mcq["answer"]) for mcq in mcqs if mcq.get("answer")]
    if not answers:
        return ""

    rows = "".join(
        '<p style="margin:0 0 6px;font-size:11px;line-height:1.45;color:#6b7280;">'
        f'<span style="font-weight:600;color:#059669;">{escape(number)}.</span> '
        f"{_linkify(answer)}"
        "</p>"
        for number, answer in answers
    )

    return (
        '<div style="margin-top:4px;padding-top:14px;border-top:1px dashed #e9d5ff;">'
        f'<p style="margin:0 0 10px;font-size:12px;font-weight:700;letter-spacing:0.4px;'
        f'text-transform:uppercase;color:{accent};">Answers</p>'
        f"{rows}"
        "</div>"
    )


def _quiz_section_text(section: dict) -> str:
    """Join parsed section lines back into quiz body text."""
    parts = list(section.get("paragraphs", []))
    parts.extend(section.get("bullets", []))
    return "\n".join(parts)


def _render_reading_item(item: str) -> str:
    match = _READING_LINE_RE.match(f"- {item}" if not item.startswith("- ") else item)
    if match:
        title, url = match.group(1).strip(), match.group(2).rstrip(".,;)")
        return (
            '<tr><td style="padding:0 0 10px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="border:1px solid #e2e8f0;border-radius:8px;background:#f8fafc;">'
            "<tr><td style=\"padding:12px 14px;\">"
            f'<a href="{escape(url)}" style="color:#1e3a5f;text-decoration:none;'
            f'font-size:14px;font-weight:700;line-height:1.4;display:block;">'
            f"{escape(title)}</a>"
            f'<span style="display:block;margin-top:4px;font-size:12px;color:#64748b;">'
            f"{escape(url)}</span>"
            "</td></tr></table></td></tr>"
        )

    return (
        '<tr><td style="padding:0 0 8px 18px;font-size:14px;line-height:1.55;color:#334155;">'
        f"• {_linkify(item)}"
        "</td></tr>"
    )


def _render_section_block(section: dict) -> str:
    title = section["title"]
    accent = _SECTION_ACCENTS.get(title, "#2563eb")
    paragraphs = section["paragraphs"]
    bullets = section["bullets"]

    if title == "Try It Yourself":
        body = " ".join(paragraphs)
        inner = (
            f'<p style="margin:0;font-size:15px;line-height:1.65;color:#78350f;">'
            f"{_linkify(body)}</p>"
        )
        if bullets:
            inner += "".join(
                f'<p style="margin:10px 0 0;font-size:14px;line-height:1.55;color:#78350f;">'
                f"• {_linkify(b)}</p>"
                for b in bullets
            )
        return (
            '<tr><td style="padding:0 28px 22px;">'
            f'{_section_heading(title, accent)}'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:#fffbeb;border:1px solid #fcd34d;border-left:4px solid {accent};'
            f'border-radius:8px;"><tr><td style="padding:16px 18px;">{inner}'
            "</td></tr></table></td></tr>"
        )

    if title == "Test Yourself":
        quiz_text = _quiz_section_text(section)
        mcqs = _parse_mcq_blocks(quiz_text)

        if mcqs:
            blocks = "".join(_render_mcq_block(mcq, accent) for mcq in mcqs)
            blocks += _render_answer_key(mcqs, accent)
        else:
            body = quiz_text or " ".join(section.get("paragraphs", []))
            blocks = (
                f'<p style="margin:0;font-size:14px;line-height:1.65;color:#334155;">'
                f"{_linkify(body)}</p>"
            )

        return (
            '<tr><td style="padding:0 28px 22px;">'
            f'{_section_heading(title, accent)}'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            f'style="background:#faf5ff;border:1px solid #e9d5ff;border-left:4px solid {accent};'
            f'border-radius:8px;"><tr><td style="padding:16px 18px;">'
            f'<p style="margin:0 0 14px;font-size:13px;color:#6b21a8;">'
            f"Quick check — answer all questions, then scroll to the answers at the end.</p>"
            f"{blocks}"
            "</td></tr></table></td></tr>"
        )

    if title in ("What Is Next Tomorrow", "What You Have Accomplished"):
        body = " ".join(paragraphs) or " ".join(bullets)
        label = "Coming Up Next" if title == "What Is Next Tomorrow" else "Track Complete"
        return (
            '<tr><td style="padding:0 28px 28px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
            'style="background:#1e3a5f;border-radius:10px;">'
            '<tr><td style="padding:20px 22px;">'
            '<p style="margin:0 0 6px;font-size:11px;font-weight:700;letter-spacing:1.2px;'
            f'text-transform:uppercase;color:#93c5fd;">{label}</p>'
            f'<p style="margin:0;font-size:16px;line-height:1.55;color:#ffffff;font-weight:600;">'
            f"{_linkify(body)}</p>"
            "</td></tr></table></td></tr>"
        )

    if title == "Further Reading":
        rows = "".join(_render_reading_item(b) for b in bullets)
        if not rows and paragraphs:
            rows = "".join(
                f'<tr><td style="padding:0 0 8px;font-size:14px;line-height:1.55;color:#334155;">'
                f"{_linkify(p)}</td></tr>"
                for p in paragraphs
            )
        return (
            '<tr><td style="padding:0 28px 22px;">'
            f'{_section_heading(title, accent)}'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}'
            "</table></td></tr>"
        )

    if title == "Key Takeaways":
        items = bullets or paragraphs
        rows = "".join(
            '<tr><td style="padding:0 0 10px;">'
            '<table role="presentation" width="100%" cellpadding="0" cellspacing="0">'
            "<tr>"
            f'<td width="28" valign="top" style="padding-top:2px;font-size:16px;color:{accent};">'
            "✓</td>"
            f'<td style="font-size:14px;line-height:1.6;color:#334155;">{_linkify(item)}</td>'
            "</tr></table></td></tr>"
            for item in items
        )
        return (
            '<tr><td style="padding:0 28px 22px;">'
            f'{_section_heading(title, accent)}'
            f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0">{rows}'
            "</table></td></tr>"
        )

    body_parts: list[str] = []
    for paragraph in paragraphs:
        body_parts.append(
            f'<p style="margin:0 0 12px;font-size:15px;line-height:1.65;color:#334155;">'
            f"{_linkify(paragraph)}</p>"
        )
    for bullet in bullets:
        body_parts.append(
            f'<p style="margin:0 0 8px 16px;font-size:14px;line-height:1.55;color:#334155;">'
            f"• {_linkify(bullet)}</p>"
        )

    return (
        '<tr><td style="padding:0 28px 22px;">'
        f'{_section_heading(title, accent)}'
        f'{"".join(body_parts)}'
        "</td></tr>"
    )


def _section_heading(title: str, accent: str) -> str:
    return (
        f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" '
        f'style="margin-bottom:12px;"><tr>'
        f'<td width="4" style="background:{accent};border-radius:2px;">&nbsp;</td>'
        f'<td style="padding-left:12px;">'
        f'<p style="margin:0;font-size:13px;font-weight:700;letter-spacing:0.6px;'
        f'text-transform:uppercase;color:{accent};">{escape(title)}</p>'
        "</td></tr></table>"
    )


def build_html_email(email_data: dict) -> str:
    """Wrap email content in a styled newsletter HTML document."""
    content = _strip_subject_from_body(email_data.get("email_content", ""))
    if not content:
        raise ValueError("Email content is empty")

    subject = email_data.get("subject", email_data.get("title", "WLH Micro-Learning"))
    title = email_data.get("title", subject)
    day = email_data.get("day")
    if day:
        badge_label, badge_value = "Day", str(day)
    else:
        badge_label, badge_value = "WLH", "•"
    sections_html = "".join(
        _render_section_block(section)
        for section in _parse_email_sections(content)
        if section.get("title")
    )
    year = datetime.now().year

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{escape(subject)}</title>
</head>
<body style="margin:0;padding:0;background-color:#eef2f7;font-family:'Segoe UI',Calibri,Arial,sans-serif;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background-color:#eef2f7;">
<tr><td align="center" style="padding:28px 16px;">
<table role="presentation" width="600" cellpadding="0" cellspacing="0"
  style="max-width:600px;width:100%;background-color:#ffffff;border-radius:12px;overflow:hidden;
  border:1px solid #e2e8f0;box-shadow:0 4px 24px rgba(15,23,42,0.08);">

  <tr><td style="background-color:#1e3a5f;padding:32px 36px 28px;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0">
      <tr>
        <td>
          <p style="margin:0 0 8px;font-size:11px;font-weight:700;letter-spacing:2px;
            text-transform:uppercase;color:#93c5fd;">Weekly Learning Hour</p>
          <h1 style="margin:0;font-size:24px;line-height:1.3;font-weight:700;color:#ffffff;">
            {escape(title)}
          </h1>
        </td>
        <td align="right" valign="top" width="72">
          <table role="presentation" cellpadding="0" cellspacing="0"
            style="background-color:#2563eb;border-radius:8px;">
            <tr><td style="padding:10px 14px;text-align:center;">
              <p style="margin:0;font-size:10px;font-weight:700;letter-spacing:1px;
                text-transform:uppercase;color:#dbeafe;">{escape(badge_label)}</p>
              <p style="margin:2px 0 0;font-size:22px;font-weight:800;color:#ffffff;line-height:1;">
                {escape(badge_value)}
              </p>
            </td></tr>
          </table>
        </td>
      </tr>
    </table>
    <p style="margin:16px 0 0;font-size:14px;line-height:1.5;color:#cbd5e1;">
      Your 5-minute micro-learning digest — curated from WLH session transcripts.
    </p>
  </td></tr>

  <tr><td style="height:4px;background:linear-gradient(90deg,#2563eb 0%,#7c3aed 50%,#0891b2 100%);
    background-color:#2563eb;font-size:0;line-height:0;">&nbsp;</td></tr>

  <tr><td style="padding:28px 0 8px;">
    {sections_html}
  </td></tr>

  <tr><td style="padding:0 28px 28px;">
    <table role="presentation" width="100%" cellpadding="0" cellspacing="0"
      style="border-top:1px solid #e2e8f0;">
      <tr><td style="padding-top:20px;text-align:center;">
        <p style="margin:0 0 6px;font-size:13px;font-weight:700;color:#1e3a5f;">
          WLH Micro-Learning
        </p>
        <p style="margin:0;font-size:12px;line-height:1.5;color:#94a3b8;">
          Generated from Weekly Learning Hour transcripts &nbsp;·&nbsp; {year}
        </p>
      </td></tr>
    </table>
  </td></tr>

</table>
</td></tr>
</table>
</body>
</html>"""


def _format_email_html(email_data: dict) -> str:
    """Convert generated plain text into a newsletter HTML email body."""
    return build_html_email(email_data)


def _validate_smtp_settings(settings: Settings) -> None:
    missing = []
    if not settings.smtp_host:
        missing.append("SMTP_HOST")
    if not settings.smtp_from_email:
        missing.append("SMTP_FROM_EMAIL")
    if missing:
        raise RuntimeError(
            "SMTP is not configured. Set these in .env: "
            + ", ".join(missing)
        )

    from_domain = (settings.smtp_from_email or "").split("@")[-1].lower()
    host = (settings.smtp_host or "").lower()
    if from_domain == "gmail.com" and "gmail" not in host:
        raise RuntimeError(
            "SMTP_HOST must be smtp.gmail.com for Gmail accounts "
            f"(currently {settings.smtp_host})."
        )
    if from_domain in {"outlook.com", "hotmail.com", "live.com"} and "office365" not in host:
        raise RuntimeError(
            "SMTP_HOST must be smtp.office365.com for Outlook/Microsoft accounts "
            f"(currently {settings.smtp_host})."
        )
    if from_domain.endswith("maqsoftware.com") and "office365" not in host and "outlook" not in host:
        raise RuntimeError(
            "SMTP_HOST must be smtp.office365.com for Microsoft 365 work accounts "
            f"(currently {settings.smtp_host})."
        )


def send_email_via_smtp(
    email_data: dict,
    recipients: list[str],
    settings: Settings | None = None,
    cc: list[str] | None = None,
) -> None:
    """Dispatch a single email through SMTP."""
    if not recipients:
        raise ValueError("No recipients provided")

    settings = settings or load_settings()
    _validate_smtp_settings(settings)

    cc_recipients = [address.strip() for address in (cc or []) if address and address.strip()]
    cc_recipients = [address for address in cc_recipients if address not in recipients]

    subject = email_data.get("subject", email_data.get("title", "WLH Micro-Learning"))
    html_body = _format_email_html(email_data)
    plain_body = _strip_subject_from_body(email_data.get("email_content", ""))

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = formataddr(("Weekly Learning Hour", settings.smtp_from_email))
    msg["Reply-To"] = settings.smtp_from_email
    msg["To"] = ", ".join(recipients)
    if cc_recipients:
        msg["Cc"] = ", ".join(cc_recipients)
    msg["Message-ID"] = make_msgid(domain=settings.smtp_from_email.split("@")[-1])
    msg.attach(MIMEText(plain_body, "plain", "utf-8"))
    msg.attach(MIMEText(html_body, "html", "utf-8"))

    envelope_recipients = list(dict.fromkeys(recipients + cc_recipients))

    def _dispatch(server: smtplib.SMTP) -> None:
        refused = server.sendmail(
            settings.smtp_from_email,
            envelope_recipients,
            msg.as_string(),
        )
        if refused:
            raise RuntimeError(f"SMTP server refused delivery for: {refused}")

    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=30) as server:
            if settings.smtp_username and settings.smtp_password:
                try:
                    server.login(settings.smtp_username, settings.smtp_password)
                except smtplib.SMTPAuthenticationError as exc:
                    raise RuntimeError(
                        "SMTP authentication failed. Check SMTP_USERNAME, SMTP_PASSWORD, "
                        f"and SMTP_HOST ({settings.smtp_host}). Original error: {exc}"
                    ) from exc
            _dispatch(server)
        logger.info(
            "SMTP sent subject=%r from=%s to=%s cc=%s via %s",
            subject,
            settings.smtp_from_email,
            recipients,
            cc_recipients,
            settings.smtp_host,
        )
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        if settings.smtp_use_tls:
            server.starttls()
        if settings.smtp_username and settings.smtp_password:
            try:
                server.login(settings.smtp_username, settings.smtp_password)
            except smtplib.SMTPAuthenticationError as exc:
                raise RuntimeError(
                    "SMTP authentication failed. Check SMTP_USERNAME, SMTP_PASSWORD, "
                    f"and SMTP_HOST ({settings.smtp_host}). Original error: {exc}"
                ) from exc
        _dispatch(server)
    logger.info(
        "SMTP sent subject=%r from=%s to=%s cc=%s via %s",
        subject,
        settings.smtp_from_email,
        recipients,
        cc_recipients,
        settings.smtp_host,
    )


def send_email():
    """CLI entry-point: send today's email."""
    email_data = get_email_for_today()

    if not email_data:
        print("Weekend or no email mapped to today. No email sent.")
        return

    recipients = load_recipients()
    cc_recipients = load_cc_recipients()
    print(f"Today weekday: {datetime.now().weekday()}")
    print(f"Sending: {email_data.get('subject', '')}")
    print(f"Recipients: {recipients}")
    if cc_recipients:
        print(f"CC: {cc_recipients}")

    send_email_via_smtp(email_data, recipients, cc=cc_recipients)
    print("Email sent successfully")


if __name__ == "__main__":
    send_email()
