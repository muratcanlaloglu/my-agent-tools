"""Direct Python usage examples for built-in tools."""

from __future__ import annotations

from my_agent_tools import get_weather, read_page, web_search


def main() -> None:
    weather = get_weather("Istanbul")
    print(weather.to_markdown())
    print("\n" + "=" * 60 + "\n")

    results = web_search("python pydantic", max_results=3)
    print(results.to_markdown())
    print("\n" + "=" * 60 + "\n")

    page = read_page("https://example.com", max_chars=2000)
    print(page.to_markdown())


if __name__ == "__main__":
    main()
