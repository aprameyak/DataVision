import io
import base64
import os
from typing import Any, Dict, Tuple, Union

import pandas as pd
from flask import Response, jsonify, send_file
from dotenv import load_dotenv

load_dotenv()

SYSTEM_PROMPT = """You are a helpful data analysis assistant. Keep responses concise and focused on the current task."""


def cleanCode(code: str) -> str:
    """Strip markdown code fences from an LLM response.

    Removes the ```python and ```json fences (and any stray ```) that LLMs
    commonly wrap around generated code, leaving the raw code or JSON body.

    Args:
        code: The raw LLM output string.

    Returns:
        The same text with code fences removed.
    """
    return code.replace("```python", "").replace("```json", "").replace("```", "")


def overview_data(df: pd.DataFrame) -> str:
    """Build a human-readable text overview of a DataFrame for LLM prompts.

    Combines column names, head/tail/sample rows, dtype info, and summary
    statistics into a single string that a model can reason over.

    Args:
        df: The DataFrame to summarize.

    Returns:
        A multi-line text overview of the DataFrame.
    """
    output = "Data Overview:\n"
    output += "Columns:\n" + ", ".join(df.columns) + "\n"
    output += "Head:\n" + df.head().to_string() + "\n"
    output += "Tail:\n" + df.tail().to_string() + "\n"
    output += "Sample:\n" + df.sample(5).to_string() + "\n"
    output += "Info:\n"

    buffer = io.StringIO()
    df.info(buf=buffer)
    buffer.seek(0)
    output += buffer.read() + "\n"
    output += "Describe:\n" + df.describe().to_string() + "\n"
    return output


def convert_plt_to_base64(fig: Any) -> str:
    """Render a matplotlib figure to a base64-encoded PNG string.

    Args:
        fig: A matplotlib Figure.

    Returns:
        Base64-encoded PNG bytes as a UTF-8 string.
    """
    buf = io.BytesIO()
    fig.savefig(buf, format='png', dpi=100, bbox_inches='tight')
    buf.seek(0)
    return base64.b64encode(buf.read()).decode('utf-8')


def send_figure_as_response(
    fig: Any,
    fmt: str = 'png',
    dpi: int = 100,
    bbox_inches: str = 'tight',
    **savefig_kwargs: Any,
) -> Response:
    """Render a matplotlib figure and send it as an image HTTP response.

    Args:
        fig: A matplotlib Figure.
        fmt: Image format passed to ``fig.savefig`` (e.g. 'png', 'svg').
        dpi: Output resolution in dots per inch.
        bbox_inches: Bounding-box option for ``savefig``.
        **savefig_kwargs: Extra keyword arguments forwarded to ``fig.savefig``.

    Returns:
        A Flask ``send_file`` response with the matching image mimetype.
    """
    buf = io.BytesIO()
    fig.savefig(buf, format=fmt, dpi=dpi, bbox_inches=bbox_inches, **savefig_kwargs)
    buf.seek(0)
    return send_file(buf, mimetype=f"image/{fmt}")


def chatllm(data: Dict[str, Any], llm: Any) -> Union[Tuple[Response, int], Response]:
    """Answer one chat turn against an LLM, appending it to the conversation history.

    Args:
        data: Request payload with ``message`` (str) and ``history`` (list of
            ``{"role", "content"}`` dicts).
        llm: A callable LLM that accepts a conversation list and returns a string.

    Returns:
        A JSON response with ``reply`` and the updated ``history``, or a 500
        JSON error response if the LLM call fails.
    """
    try:
        user_msg = data.get("message")
        history = data.get("history")

        conversation = history + [{"role": "user", "content": user_msg}]
        print("Sending to LLM:", conversation)

        response = llm.invoke(conversation)

        return jsonify({
            "reply": response,
            "history": conversation + [{"role": "assistant", "content": response}]
        })
    except Exception as e:
        return jsonify({"error": str(e)}), 500
