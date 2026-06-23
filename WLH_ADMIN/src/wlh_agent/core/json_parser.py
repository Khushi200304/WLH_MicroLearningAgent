import json
import re
from typing import Any
 
 
def normalize_json_content(content: str) -> str:
    text = content.strip()
 
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
 
    text = re.sub(r"^\s*json\s*", "", text, flags=re.IGNORECASE).strip()
 
    start = text.find("{")
    if start == -1:
        return text
 
    depth = 0
    for index in range(start, len(text)):
        if text[index] == "{":
            depth += 1
        elif text[index] == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
 
    return text[start:]
 
 
def _repair_truncated_json(text: str) -> str:
    """
    Attempts to close a truncated JSON object so json.loads can parse it.
    Strategy: close any open string, then close open braces in reverse order.
    This is a best-effort repair for the specific Ollama truncation pattern
    where email_content is cut off mid-string.
    """
    depth = 0
    in_string = False
    escaped = False
 
    for ch in text:
        if escaped:
            escaped = False
            continue
        if ch == "\\":
            escaped = True
            continue
        if ch == '"' and not in_string:
            in_string = True
            continue
        if ch == '"' and in_string:
            in_string = False
            continue
        if not in_string:
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
 
    suffix = ""
    if in_string:
        suffix += '"'
 
    suffix += "}" * max(depth, 0)
    return text + suffix
 
 
def _escape_literal_newlines_in_strings(text: str) -> str:
    """
    Fixes the most common Ollama JSON failure: literal newlines inside string values.
    Walks the text char by char; inside a JSON string, replaces bare \n and \r with \\n / \\r.
    Also strips markdown bold (**text**) from inside strings.
    """
    result = []
    in_string = False
    escaped = False
 
    for ch in text:
        if escaped:
            escaped = False
            result.append(ch)
            continue
        if ch == "\\" and in_string:
            escaped = True
            result.append(ch)
            continue
        if ch == '"':
            in_string = not in_string
            result.append(ch)
            continue
        if in_string:
            if ch == "\n":
                result.append("\\n")
                continue
            if ch == "\r":
                result.append("\\r")
                continue
            if ch == "\t":
                result.append("\\t")
                continue
        result.append(ch)
 
    return "".join(result)
 
 
def _strip_markdown_from_strings(text: str) -> str:
    """
    Removes markdown bold (**text**) from inside JSON string values.
    Ollama sometimes generates **Section Header** inside email_content.
    """
    return text.replace("**", "")
 
 
def loads_model_json(raw: str) -> dict[str, Any]:
    normalized = normalize_json_content(raw)
    normalized = _strip_markdown_from_strings(normalized)
    normalized = _escape_literal_newlines_in_strings(normalized)
    normalized = re.sub(r"\\\s*\r?\n\s*", " ", normalized)
    normalized = re.sub(r'\\(?!["\\/bfnrtu])', r"\\\\", normalized)
    normalized = re.sub(r',\s*([\]}])', r'\1', normalized)
 
    try:
        parsed = json.loads(normalized, strict=False)
    except json.JSONDecodeError:
        repaired = _repair_truncated_json(normalized)
        repaired = _escape_literal_newlines_in_strings(repaired)
        try:
            parsed = json.loads(repaired, strict=False)
        except json.JSONDecodeError as exc:
            raise ValueError(
                f"Model did not return valid JSON: {normalized[:500]}"
            ) from exc
 
    if not isinstance(parsed, dict):
        raise ValueError("Model JSON response must be an object.")
 
    return parsed
 