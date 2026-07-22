import json

import pytest

from workers.run_omega_checkpoint import validate_final


def write_report(path, *, triangles=500_000, native_hash="NATIVE", stl_hash="STL"):
    path.write_text(
        json.dumps(
            {
                "final_reload": {
                    "triangles": triangles,
                    "components": 1,
                    "watertight": True,
                    "winding_consistent": True,
                },
                "repair": {"meshfix_used": False},
                "output_sha256": stl_hash,
                "native_output_sha256": native_hash,
            }
        ),
        encoding="utf-8",
    )


def test_validate_final_uses_native_geometry_hash_independently_of_stl(tmp_path):
    report = tmp_path / "report.json"
    write_report(report)

    result = validate_final(report, None, "NATIVE")

    assert result["output_sha256"] == "STL"


def test_validate_final_rejects_wrong_native_hash(tmp_path):
    report = tmp_path / "report.json"
    write_report(report)

    with pytest.raises(RuntimeError, match="native_sha256"):
        validate_final(report, None, "DIFFERENT")
