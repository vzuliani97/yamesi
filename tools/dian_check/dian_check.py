#!/usr/bin/env python3
"""Independent checker for the CUFE and QR of Colombian electronic invoices (Resolución DIAN 000165 de 2023).

The API computes the CUFE in TypeScript (backend/src/invoices/cufe.ts). This tool computes it again, separately,
from the same fields, so an accountant or an auditor can confirm that a printed invoice's CUFE matches its data
without trusting the system that issued it.

Usage:
    python3 tools/dian_check/dian_check.py cufe invoice.json          # print the CUFE of the fields in the file
    python3 tools/dian_check/dian_check.py verify invoice.json        # exit 1 if the file's "cufe" does not match
    python3 tools/dian_check/dian_check.py vectors                    # check the shared contract vectors

invoice.json holds the CUFE fields named as in the annex (numFac, fecFac, horFac, valFac, valImp1, valImp2,
valImp3, valTot, nitOfe, numAdq, clTec, tipoAmbiente), either at the top level or under "input", and for
"verify" also the printed "cufe".
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

FIELDS = ("numFac", "fecFac", "horFac", "valFac", "valImp1", "valImp2", "valImp3",
          "valTot", "nitOfe", "numAdq", "clTec", "tipoAmbiente")
AMOUNT = re.compile(r"^\d+\.\d{2}$")
QR_BASE_URL = {
    "1": "https://catalogo-vpfe.dian.gov.co/document/searchqr?documentkey=",
    "2": "https://catalogo-vpfe-hab.dian.gov.co/document/searchqr?documentkey=",
}
VECTORS = Path(__file__).resolve().parents[2] / "backend" / "test" / "contracts" / "cufe-vectors.json"


class InvoiceError(ValueError):
    """The fields cannot produce a valid CUFE (missing, malformed or inconsistent)."""


def validate(fields: dict[str, str]) -> None:
    missing = [name for name in FIELDS if name not in fields]
    if missing:
        raise InvoiceError(f"missing fields: {', '.join(missing)}")
    for name in ("valFac", "valImp1", "valImp2", "valImp3", "valTot"):
        if not AMOUNT.match(fields[name]):
            raise InvoiceError(f"{name} must have exactly two decimals, e.g. 1500000.00 (got {fields[name]!r})")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fields["fecFac"]):
        raise InvoiceError(f"fecFac must be YYYY-MM-DD (got {fields['fecFac']!r})")
    if not re.fullmatch(r"\d{2}:\d{2}:\d{2}[-+]\d{2}:\d{2}", fields["horFac"]):
        raise InvoiceError(f"horFac must be HH:MM:SS with offset, e.g. 10:53:10-05:00 (got {fields['horFac']!r})")
    if fields["tipoAmbiente"] not in QR_BASE_URL:
        raise InvoiceError("tipoAmbiente must be '1' (production) or '2' (test)")
    taxes = sum(int(fields[n].replace(".", "")) for n in ("valImp1", "valImp2", "valImp3"))
    if int(fields["valFac"].replace(".", "")) + taxes != int(fields["valTot"].replace(".", "")):
        raise InvoiceError("valTot is not valFac plus the three taxes")


def compute_cufe(fields: dict[str, str]) -> str:
    """SHA-384 of the fields concatenated in the annex's order, with tax codes 01 (VAT), 04 (consumption), 03 (ICA)."""
    validate(fields)
    chain = (fields["numFac"] + fields["fecFac"] + fields["horFac"] + fields["valFac"]
             + "01" + fields["valImp1"] + "04" + fields["valImp2"] + "03" + fields["valImp3"]
             + fields["valTot"] + fields["nitOfe"] + fields["numAdq"] + fields["clTec"] + fields["tipoAmbiente"])
    return hashlib.sha384(chain.encode("utf-8")).hexdigest()


def qr_content(fields: dict[str, str], cufe: str, val_otro_im: str) -> str:
    """Text of the invoice's QR code (annex 11.1.7)."""
    return "\n".join([
        f"NumFac: {fields['numFac']}",
        f"FecFac: {fields['fecFac']}",
        f"HorFac: {fields['horFac']}",
        f"NitFac: {fields['nitOfe']}",
        f"DocAdq: {fields['numAdq']}",
        f"ValFac: {fields['valFac']}",
        f"ValIva: {fields['valImp1']}",
        f"ValOtroIm: {val_otro_im}",
        f"ValTolFac: {fields['valTot']}",
        f"CUFE: {cufe}",
        f"{QR_BASE_URL[fields['tipoAmbiente']]}{cufe}",
    ])


def _load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data


def _fields(data: dict) -> dict[str, str]:
    source = data.get("input", data)
    return {name: str(source[name]) for name in FIELDS if name in source}


def check_vectors(path: Path = VECTORS) -> list[str]:
    """Returns the names of the vectors this implementation disagrees with (empty means all match)."""
    failures = []
    for vector in _load(path)["vectors"]:
        cufe = compute_cufe(vector["input"])
        if cufe != vector["cufe"] or qr_content(vector["input"], cufe, vector["valOtroIm"]) != vector["qr"]:
            failures.append(vector["name"])
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("cufe", "verify"):
        sub.add_parser(name).add_argument("file", type=Path)
    sub.add_parser("vectors").add_argument("file", type=Path, nargs="?", default=VECTORS)
    args = parser.parse_args(argv)

    try:
        if args.command == "vectors":
            failures = check_vectors(args.file)
            for name in failures:
                print(f"MISMATCH {name}", file=sys.stderr)
            print(f"{'OK' if not failures else 'FAIL'}: checked {args.file.name}")
            return 1 if failures else 0

        data = _load(args.file)
        cufe = compute_cufe(_fields(data))
        if args.command == "cufe":
            print(cufe)
            return 0
        printed = str(data.get("cufe", "")).lower()
        if printed == cufe:
            print(f"OK: the CUFE matches the invoice data ({cufe[:16]}…)")
            return 0
        print(f"MISMATCH: printed {printed or '(none)'}\n          computed {cufe}", file=sys.stderr)
        return 1
    except InvoiceError as error:
        print(f"INVALID: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
