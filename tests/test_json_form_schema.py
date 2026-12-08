# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
The JSON Schema of the JSON form: generated from the model, committed, and obeyed.

A document is validated as any JSON reader parses it, integers as integers, since
the schema describes the text rather than the Decimals pybers reads it into.
"""

import json
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import cast

import jsonschema
import pytest

import pybers
from conftest import allDocuments, findDocumentPath, writeSharedForm
from pybers.interchange._jsontext import writeJsonText
from pybers.interchange._schema import buildJsonFormSchema, schemaPath

# Keywords that make validity depend on context, which the memo cannot handle.
contextKeywords: frozenset[str] = frozenset({
    "$dynamicRef", "$dynamicAnchor", "$recursiveRef", "$id",
    "unevaluatedProperties", "unevaluatedItems",
})


def listSchemaKeywords(node: object) -> set[str]:
    """Return every key in a schema."""
    if isinstance(node, dict):
        return set(node).union(*map(listSchemaKeywords, node.values()))
    if isinstance(node, list):
        return set().union(*map(listSchemaKeywords, node))
    return set()


@cache
def buildValidator() -> jsonschema.Draft202012Validator:
    """Return a validator that skips parts it has already found valid."""
    plainRef = jsonschema.Draft202012Validator.VALIDATORS["$ref"]
    validParts: set[tuple[str, str]] = set()

    def listSchemaErrors(
        validator: jsonschema.Draft202012Validator, ref: str, instance: object,
        schema: dict[str, object],
    ) -> Iterator[jsonschema.ValidationError]:
        key = (ref, json.dumps(instance, sort_keys=True))
        if key not in validParts:
            errors = list(plainRef(validator, ref, instance, schema))
            if not errors:
                validParts.add(key)
            yield from errors

    remembering = jsonschema.validators.extend(  # type: ignore[no-untyped-call]
        jsonschema.Draft202012Validator, {"$ref": listSchemaErrors}
    )
    return cast(jsonschema.Draft202012Validator,
                remembering(json.loads(schemaPath.read_text())))


def testTheSchemaHoldsNoKeywordThatDependsOnContext() -> None:
    schema = json.loads(schemaPath.read_text())
    assert not listSchemaKeywords(schema) & contextKeywords


def findSchemaError(text: str) -> str | None:
    """Return the deepest reason JSON text breaks the schema, or None when it obeys."""
    errors = buildValidator().iter_errors(json.loads(text))
    found = jsonschema.exceptions.best_match(errors)
    return None if found is None else f"{found.json_path}: {found.message}"


def testTheCommittedSchemaIsWhatTheModelGenerates() -> None:
    generated = writeJsonText(buildJsonFormSchema()) + "\n"
    assert schemaPath.read_text() == generated, (
        "The JSON form changed. Run "
        "`.venv/bin/python3 -m tools.local.jsonform_schema`, "
        "and move jsonFormVersion as docs/decisions.md requires."
    )


def testTheSchemaIsValidJsonSchema() -> None:
    jsonschema.Draft202012Validator.check_schema(json.loads(schemaPath.read_text()))


def testTheSchemaPinsTheFormsVersion() -> None:
    schema = json.loads(schemaPath.read_text())
    version = schema["$defs"]["DocumentJsonForm"]["properties"]["jsonFormVersion"]
    assert version["const"] == pybers.jsonFormVersion


@pytest.mark.parametrize("path", allDocuments, ids=lambda path: path.stem)
def testEveryDocumentObeysTheSchema(path: Path) -> None:
    assert findSchemaError(writeSharedForm(path)) is None


def testEveryPartObeysTheSchema() -> None:
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    sheet = document.sheet("Sheet 1")
    table = sheet.table("Table 1")
    for text in (pybers.formatJsonForm(sheet), pybers.formatJsonForm(table),
                 pybers.formatJsonForm(table, "A1:A3"),
                 pybers.formatJsonForm(table.cell("A11"))):
        assert findSchemaError(text) is None


def testTheSchemaRejectsAValueOfAnotherKind() -> None:
    document = pybers.open(findDocumentPath("20-formula-shapes"))
    table = document.sheet("Sheet 1").tables[0]
    tree = json.loads(pybers.formatJsonForm(table.cell("A11")))
    tree["table"]["cells"][0]["value"] = "text in a number cell"
    assert findSchemaError(json.dumps(tree)) is not None


def testTheSchemaMarksValueCachedReadOnly() -> None:
    schema = json.loads(schemaPath.read_text())
    cell = schema["$defs"]["CellForm"]
    assert cell["properties"]["valueCached"]["readOnly"] is True
    assert "valueCached" not in cell["required"]
