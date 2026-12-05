import pydantic

import agentic_society


def test_package_metadata_and_pydantic_v2() -> None:
    assert agentic_society.__version__ == "0.1.0"
    assert int(pydantic.__version__.split(".")[0]) >= 2
