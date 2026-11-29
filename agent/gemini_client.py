
import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()

API_KEY = os.getenv("GEMINI_API_KEY")

if not API_KEY:
    raise RuntimeError("GEMINI_API_KEY is missing from .env")

client = genai.Client(
    api_key=API_KEY,
    http_options=types.HttpOptions(timeout=25000)
)

# Primary model and automatic fallback
MODEL_NAMES = [
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite"
]

TRANSIENT_ERRORS = {
    "ConnectError",
    "ConnectTimeout",
    "ReadError",
    "ReadTimeout",
    "WriteError",
    "WriteTimeout",
    "RemoteProtocolError",
    "PoolTimeout",
    "NetworkError",
    "ConnectionError",
    "TimeoutException",
    "ServerError"
}


def ask_gemini(prompt: str) -> str:
    last_error = None

    for model_name in MODEL_NAMES:
        try:
            print(f"Trying Gemini model: {model_name}")

            response = client.models.generate_content(
                model=model_name,
                contents=prompt
            )

            if not response.text:
                raise RuntimeError(
                    f"{model_name} returned an empty response."
                )

            print(f"Gemini response received from {model_name}")
            return response.text

        except Exception as error:
            last_error = error

            status_code = getattr(error, "code", None)
            error_name = type(error).__name__

            is_transient = (
                error_name in TRANSIENT_ERRORS
                or isinstance(error, (TimeoutError, ConnectionError))
                or (
                    isinstance(error, errors.APIError)
                    and status_code in (429, 500, 502, 503, 504)
                )
            )

            if not is_transient:
                raise

            print(
                f"{model_name} temporarily unavailable "
                f"({error_name}, status={status_code})."
            )

            print("Trying the next available Gemini model...")

    raise RuntimeError(
        "All configured Gemini models are temporarily unavailable. "
        "Please retry after some time."
    ) from last_error


if __name__ == "__main__":
    print(
        ask_gemini(
            "Reply with exactly: AutoFix AI Gemini connection successful."
        )
    )

