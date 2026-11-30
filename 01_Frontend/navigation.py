"""Registry of the four main sections so views can link to each other
with st.switch_page without circular imports. Populated by app.py."""

PAGES: dict = {}


def get_page(key: str):
    return PAGES[key]
