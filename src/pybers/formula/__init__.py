# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Richard P Ulivella
"""\
Formulas: the nodes a file stores, the text a person types, and both directions.

One feature, whole. `nodes` is what a cell holds, `functions` names the calls,
`syntax` holds the operator table both text directions share, `parse` turns text
into nodes and `render` turns nodes back into the text Numbers displays. `_read`
and `_write` are the archive halves and are private, so adding a formula capability
touches this directory and no other.

**A formula is a postfix node array, never text.** `TSCE.FormulaArchive` has one
content field and no string to put a formula in, so the text here is a constructor
on the way in and a rendering on the way out. Nothing in this package puts text in
a file.

**A reference is a signed offset from the cell holding it**, which is why every
conversion between nodes and text takes that cell, and why one stored archive
serves every cell a formula was dragged into.
"""

from pybers.formula.formatting import formatFormula
from pybers.formula.functions import (
    ArgumentCountError,
    NumbersFunction,
    NumbersFunctionAvailability,
    UnknownFunctionError,
    findFunction,
    findFunctionIndex,
    findFunctionName,
    findFunctionNamed,
)
from pybers.formula.nodes import (
    Coordinate,
    Formula,
    FormulaBinding,
    FormulaError,
    FormulaFunctionCall,
    FormulaGroup,
    FormulaLambda,
    FormulaNode,
    FormulaRange,
    FormulaReference,
    FormulaReferenceLoss,
    FormulaUnknownCall,
    FormulaVariable,
    NodeContent,
    Span,
)
from pybers.formula.parse import parseFormula
from pybers.formula.relocation import FormulaReferenceRelocation
from pybers.formula.syntax import FormulaSyntaxError

__all__ = [
    "ArgumentCountError",
    "Coordinate",
    "Formula",
    "FormulaBinding",
    "FormulaError",
    "FormulaFunctionCall",
    "FormulaGroup",
    "FormulaLambda",
    "FormulaNode",
    "FormulaRange",
    "FormulaReference",
    "FormulaReferenceLoss",
    "FormulaReferenceRelocation",
    "FormulaSyntaxError",
    "FormulaUnknownCall",
    "FormulaVariable",
    "NumbersFunctionAvailability",
    "NodeContent",
    "NumbersFunction",
    "Span",
    "UnknownFunctionError",
    "findFunction",
    "findFunctionIndex",
    "findFunctionName",
    "findFunctionNamed",
    "parseFormula",
    "formatFormula",
]
