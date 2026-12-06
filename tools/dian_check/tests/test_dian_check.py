"""The Python checker must agree with the DIAN's example and with the API's own vectors."""
import json

import pytest

from dian_check import InvoiceError, check_vectors, compute_cufe, main, qr_content

DIAN_EXAMPLE = {
    "numFac": "323200000129", "fecFac": "2019-01-16", "horFac": "10:53:10-05:00",
    "valFac": "1500000.00", "valImp1": "285000.00", "valImp2": "0.00", "valImp3": "0.00", "valTot": "1785000.00",
    "nitOfe": "700085371", "numAdq": "800199436", "clTec": "693ff6f2a553c3646a063436fd4dd9ded0311471",
    "tipoAmbiente": "1",
}
DIAN_CUFE = "8bb918b19ba22a694f1da11c643b5e9de39adf60311cf179179e9b33381030bcd4c3c3f156c506ed5908f9276f5bd9b4"


def test_reproduces_the_dian_official_example():
    assert compute_cufe(DIAN_EXAMPLE) == DIAN_CUFE


def test_agrees_with_every_vector_the_api_checks():
    assert check_vectors() == []


def test_qr_points_to_the_dian_catalogue_of_the_right_environment():
    qr = qr_content({**DIAN_EXAMPLE, "tipoAmbiente": "2"}, DIAN_CUFE, "0.00")
    assert qr.endswith(f"https://catalogo-vpfe-hab.dian.gov.co/document/searchqr?documentkey={DIAN_CUFE}")
    assert qr.splitlines()[0] == "NumFac: 323200000129"


@pytest.mark.parametrize("field, value", [("valTot", "1785001.00"), ("numAdq", "800199437"), ("horFac", "10:53:11-05:00")])
def test_any_changed_field_changes_the_cufe(field, value):
    changed = {**DIAN_EXAMPLE, field: value}
    if field == "valTot":
        changed["valFac"] = "1500001.00"  # keep the totals consistent so only the hash input differs
    assert compute_cufe(changed) != DIAN_CUFE


@pytest.mark.parametrize("field, value, message", [
    ("valFac", "1500000", "two decimals"),
    ("fecFac", "16/01/2019", "YYYY-MM-DD"),
    ("horFac", "10:53:10", "offset"),
    ("tipoAmbiente", "3", "tipoAmbiente"),
    ("valTot", "1785000.01", "valTot is not"),
])
def test_rejects_malformed_or_inconsistent_fields(field, value, message):
    with pytest.raises(InvoiceError, match=message):
        compute_cufe({**DIAN_EXAMPLE, field: value})


def test_rejects_missing_fields():
    fields = dict(DIAN_EXAMPLE)
    del fields["clTec"]
    with pytest.raises(InvoiceError, match="clTec"):
        compute_cufe(fields)


def test_verify_accepts_a_matching_invoice_and_rejects_a_tampered_one(tmp_path, capsys):
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"input": DIAN_EXAMPLE, "cufe": DIAN_CUFE.upper()}))
    assert main(["verify", str(good)]) == 0

    tampered = tmp_path / "tampered.json"
    tampered.write_text(json.dumps({**DIAN_EXAMPLE, "valFac": "1400000.00", "valTot": "1685000.00", "cufe": DIAN_CUFE}))
    assert main(["verify", str(tampered)]) == 1
    assert "MISMATCH" in capsys.readouterr().err


def test_invalid_input_exits_2(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({**DIAN_EXAMPLE, "valFac": "1500000"}))
    assert main(["cufe", str(bad)]) == 2


def test_cufe_command_prints_the_hash(tmp_path, capsys):
    invoice = tmp_path / "invoice.json"
    invoice.write_text(json.dumps(DIAN_EXAMPLE))
    assert main(["cufe", str(invoice)]) == 0
    assert capsys.readouterr().out.strip() == DIAN_CUFE


def test_vectors_command_passes():
    assert main(["vectors"]) == 0
