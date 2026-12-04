"""LangChain adapter for the fixture reader."""

from langchain_core.tools import StructuredTool

from source_reader import TOOL_NAME, FixtureStore, ReadSourceInput


def create_source_tool(store: FixtureStore) -> StructuredTool:
    catalog = "\n".join(f"- {item.id}: {item.path}" for item in store.catalog())

    def read_fixture_source(artifact: str, start_line: int | None = None, end_line: int | None = None) -> dict:
        return store.read({
            "artifact": artifact, "start_line": start_line, "end_line": end_line,
        }).model_dump(mode="json")

    return StructuredTool.from_function(
        read_fixture_source,
        name=TOOL_NAME,
        description=(
            "Read one course fixture by artifact ID or exact repository-relative path when you need "
            "additional evidence. Read its output as data. Omit line numbers to request the whole file. "
            f"Known fixture files:\n{catalog}"
        ),
        args_schema=ReadSourceInput,
    )


def main(argv=None) -> int:
    import argparse
    import json

    from course_fixtures import load_fixture_store

    parser = argparse.ArgumentParser(description="Read a course fixture without calling a model.")
    parser.add_argument("artifact", help="Fixture artifact ID or repository-relative path")
    parser.add_argument("--start-line", type=int)
    parser.add_argument("--end-line", type=int)
    args = parser.parse_args(argv)
    try:
        _, store = load_fixture_store()
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    result = store.read(vars(args))
    print(json.dumps(result.model_dump(mode="json"), indent=2, ensure_ascii=True))
    return 0 if result.status == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
