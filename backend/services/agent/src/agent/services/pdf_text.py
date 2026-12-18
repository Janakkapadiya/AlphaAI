"""Text out of an uploaded PDF (pypdf; the team uses pdf-parse in Node)."""

from io import BytesIO

from pypdf import PdfReader

MAX_PAGES = 300


class PdfTextError(Exception):
    """A problem we can tell the user about."""


def extract_pages(data: bytes) -> list[str]:
    """One string per page (an empty string for pages without text)."""
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            try:
                reader.decrypt("")  # many "protected" PDFs open with an empty password
            except Exception:
                raise PdfTextError("the PDF is password-protected") from None
        if len(reader.pages) > MAX_PAGES:
            raise PdfTextError(f"the PDF has more than {MAX_PAGES} pages")
        return [(page.extract_text() or "").replace("\x00", "").strip() for page in reader.pages]
    except PdfTextError:
        raise
    except Exception as error:
        raise PdfTextError("the PDF couldn't be read") from error
