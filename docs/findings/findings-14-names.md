# Findings: how pybers names its functions

An audit of every function, method and nested function in `src/`, `tests/` and `tools/`, `src/pybers/_generated/` aside, against the house style in `CLAUDE.md` and the verbs `docs/vocabulary.md` defines. Made for PYB-334 on 7 December 2026 with `findFileNameFaults` in `tests/test_naming.py`, which reads every name this audit reads. Back to the [index](FINDINGS.md).

## How a name is read

A name splits into camelCase words, and a word's position decides whether it is read as a verb or a noun, as `docs/vocabulary.md` says of `formatCellFormat`. A verb is one the vocabulary's Verbs table defines or one `leadingVerbs` lists for internal names alone.

- A method passes when it ends in a verb, when it is one word, since its instance is the noun, or when it opens with a form taken from Python: `from`, `as`, `to`, `is`, or a verb in the third person.
- A function, nested or not, passes when it opens with a verb or a form taken from Python. A test opens with `test`, which pytest requires.
- A property names a value, as `tableStyle`, `rowSpan` and `mergeAnchored` do, so one of more than one word must not end in a verb. No property broke this rule.
- Python's special methods, pytest's hooks and fixtures, `main` and a method a framework calls by its spelling, such as `tzinfo.utcoffset`, keep their names.

## The verbs

`leadingVerbs` held 108 verbs, 30 of them naming one function each, and many meant what another verb already meant: `patch` and `apply`, `edit`, `rewrite` and `update`, `forge`, `generate` and `build`. A verb now stays only where no other verb means the same, so the list holds 39, beside the 24 `docs/vocabulary.md` defines. `compose` names a message alone, as the vocabulary defines it, and 49 functions that built an archive, a style or a case now open with `build`. No name or sentence says `refuse`: a message declining what it was given is a rejection, as `docs/message-design.md` names the shape, and the word survives here only in the names this audit found.

| Folded into | Verbs it replaced |
| --- | --- |
| `set` | assign, attach, place, retype, mark, bind, repoint, draw, replace |
| `update` | edit, rewrite, mutate, reconcile |
| `remove` | delete, drop, clear, detach, lift |
| `move` | relocate, remap |
| `find` | locate, require, except that a lookup raising for a missing part takes the vocabulary's noun alone, `registry.component` |
| `show` | print, report |
| `format`, `parse` | quote, convert, unquote, tokenize |
| `iterate`, `resolve`, `add`, `copy` | walk, unwrap, register and emit and record, borrow |
| `apply` | patch, adopt, finish |
| `build` | forge, generate, allocate, continue, and compose for anything but a message |
| `read`, `list`, `map` | load and extract, collect and survey and derive, index |
| `count`, `sort`, `run`, `close`, `render`, `request` | recount, order and rank, restart, stop, summarize, answer |
| `validate`, for a guard raising only when an input breaks a rule | `refuse`, and `check` where a check raised |
| `raise`, for a function that always raises | `refuse`, `fail` |
| the yes-or-no form `is`, or `check` for findings a person reads | confirm, verify, carries, negate, cut, and check where a check answered yes or no |

## Duplicates the audit found

Two names for one act led to two implementations of it. `patchSlotValue` wrote a reference into a slot already filled, which `applySlotValue` already does for any slot, so it is gone and its three callers use `applySlotValue`. `tools/local/lib/functiontable.py` declared its own `NumbersFunction`, whose `unbounded` disagreed with the library's for a reserved function, so `functions_extract.py` printed a reserved function as unbounded. The extractor now builds `pybers.NumbersFunction`, with `pybers.NumbersFunctionAvailability` exported for its `availability`.

## What the audit found

478 faults on 455 names, each renamed as the last column shows.

| Fault | Criterion | Names |
| --- | --- | --- |
| A method that does not end in a verb | AC 3.1 | 76 |
| A function that does not open with a verb | AC 3.2, nested functions included | 32 |
| A verb and no noun | AC 3.3 | 22 |
| A name ending in a preposition | AC 3.4 | 72 |
| An underscore other than a leading one | AC 3.5 | 276 |


## A method that does not end in a verb

| File | Line | Name | Now |
| --- | --- | --- | --- |
| `src/pybers/_engine/remapping.py` | 31 | `storedSpanCut` | `isStoredSpanCut` |
| `src/pybers/_persistence/container.py` | 109 | `iwaFile` | `iwaFileFind` |
| `src/pybers/_persistence/decimal128.py` | 74 | `finiteParts` | `finitePartsSplit` |
| `src/pybers/_persistence/index.py` | 127 | `typeOf` | `referenceTypeFind` |
| `src/pybers/_persistence/iwa.py` | 120 | `messageReplace` | `messageSet` |
| `src/pybers/_persistence/metadata.py` | 94 | `componentRequire` | `component` |
| `src/pybers/_persistence/metadata.py` | 103 | `identifierAllocate` | `identifierBuild` |
| `src/pybers/_persistence/metadata.py` | 110 | `componentMember` | `componentMemberFind` |
| `src/pybers/_persistence/metadata.py` | 165 | `componentNamed` | `locatorComponentFind` |
| `src/pybers/_persistence/metadata.py` | 178 | `archiveReplace` | `archiveSet` |
| `src/pybers/_persistence/metadata.py` | 191 | `strongReferencesOf` | `strongReferencesRead` |
| `src/pybers/_persistence/metadata.py` | 198 | `referencesReconcile` | `referencesUpdate` |
| `src/pybers/_persistence/metadata.py` | 235 | `strongReferencesDerive` | `strongReferencesList` |
| `src/pybers/_persistence/metadata.py` | 251 | `externalFor` | `externalReferenceFind` |
| `src/pybers/_persistence/pool.py` | 74 | `keyFor` | `keySet` |
| `src/pybers/addressing/lines.py` | 89 | `axisMaps` | `axisMapsSplit` |
| `src/pybers/cli/_console.py` | 123 | `statusStop` | `statusClose` |
| `src/pybers/cli/_console.py` | 129 | `progressStop` | `progressClose` |
| `src/pybers/document/sheets.py` | 1286 | `_paragraphStyleUsersRepoint` | `_paragraphStyleUsersSet` |
| `src/pybers/document/sheets.py` | 1331 | `_ownersLink` | `_ownersSet` |
| `src/pybers/formula/formatting.py` | 281 | `stepBare` | `bareNodeWrite` |
| `src/pybers/formula/formatting.py` | 299 | `stepGroup` | `groupWrite` |
| `src/pybers/formula/formatting.py` | 315 | `stepCall` | `callWrite` |
| `src/pybers/formula/formatting.py` | 324 | `stepVariable` | `variableWrite` |
| `src/pybers/formula/formatting.py` | 334 | `stepEndScope` | `endScopeWrite` |
| `src/pybers/formula/formatting.py` | 351 | `stepLambda` | `lambdaWrite` |
| `src/pybers/formula/formatting.py` | 359 | `stepOperator` | `operatorWrite` |
| `src/pybers/formula/parse.py` | 156 | `parseExpression` | `expressionParse` |
| `src/pybers/formula/parse.py` | 171 | `parseComparison` | `comparisonParse` |
| `src/pybers/formula/parse.py` | 181 | `parseConcatenation` | `concatenationParse` |
| `src/pybers/formula/parse.py` | 185 | `parseAdditive` | `additiveParse` |
| `src/pybers/formula/parse.py` | 192 | `parseMultiplicative` | `multiplicativeParse` |
| `src/pybers/formula/parse.py` | 199 | `parseBinary` | `binaryParse` |
| `src/pybers/formula/parse.py` | 212 | `parseUnary` | `unaryParse` |
| `src/pybers/formula/parse.py` | 226 | `parsePower` | `powerParse` |
| `src/pybers/formula/parse.py` | 233 | `parsePostfix` | `postfixParse` |
| `src/pybers/formula/parse.py` | 239 | `parsePrimary` | `primaryParse` |
| `src/pybers/formula/parse.py` | 274 | `parseNamed` | `namedParse` |
| `src/pybers/formula/parse.py` | 288 | `emitPiece` | `pieceAdd` |
| `src/pybers/formula/parse.py` | 317 | `emitAddress` | `addressAdd` |
| `src/pybers/formula/parse.py` | 342 | `parseCall` | `callParse` |
| `src/pybers/formula/parse.py` | 358 | `parseArgument` | `argumentParse` |
| `src/pybers/formula/parse.py` | 374 | `parseFunction` | `functionParse` |
| `src/pybers/formula/parse.py` | 404 | `parseArguments` | `argumentsParse` |
| `src/pybers/formula/parse.py` | 438 | `parseLet` | `letParse` |
| `src/pybers/formula/parse.py` | 494 | `parseLambda` | `lambdaParse` |
| `src/pybers/selection/selector.py` | 289 | `skipSpaces` | `spacesSkip` |
| `src/pybers/selection/selector.py` | 293 | `startsWith` | `matchesToken` |
| `src/pybers/selection/selector.py` | 298 | `findPseudoName` | `pseudoNameFind` |
| `src/pybers/selection/selector.py` | 415 | `negatesConditions` | `isNegatingConditions` |
| `src/pybers/table/_conditions.py` | 84 | `keyFor` | `keyMove` |
| `src/pybers/table/_conditions.py` | 102 | `keyForConditions` | `conditionsKeySet` |
| `src/pybers/table/_lines.py` | 43 | `storedSpanCut` | `isStoredSpanCut` |
| `src/pybers/table/_tiles.py` | 317 | `rowFor` | `rowRead` |
| `src/pybers/table/_tiles.py` | 328 | `tileFor` | `tileRead` |
| `src/pybers/table/borders.py` | 223 | `edgesDraw` | `edgesSet` |
| `src/pybers/table/borders.py` | 309 | `facingPairsLift` | `facingPairsRemove` |
| `src/pybers/table/borders.py` | 348 | `cellsCarry` | `cellBordersMove` |
| `src/pybers/table/cell.py` | 365 | `_valueChange` | `_valueSet` |
| `src/pybers/table/cell.py` | 402 | `_controlKept` | `_isControlKept` |
| `src/pybers/table/cells.py` | 166 | `_cellStyleInherited` | `_cellStyleInheritedFind` |
| `src/pybers/table/cells.py` | 172 | `_paragraphStyleInherited` | `cellParagraphStyleInheritedFind` |
| `src/pybers/table/cells.py` | 481 | `_rangeSingle` | `_boundedRangeResolve` |
| `tools/local/lib/machoreader.py` | 135 | `_readSegment` | `_segmentRead` |
| `tools/local/lib/machoreader.py` | 156 | `_readSymbols` | `_symbolsRead` |
| `tools/local/lib/machoreader.py` | 168 | `_readFunctionStarts` | `_functionStartsRead` |
| `tools/local/lib/machoreader.py` | 189 | `fileOffset` | `fileOffsetFind` |
| `tools/local/lib/machoreader.py` | 196 | `pointerAt` | `pointerRead` |
| `tools/local/lib/machoreader.py` | 203 | `stringAt` | `stringRead` |
| `tools/local/lib/machoreader.py` | 214 | `constantStringAt` | `constantStringRead` |
| `tools/local/lib/machoreader.py` | 228 | `functionBounds` | `functionBoundsFind` |
| `tools/local/lib/machoreader.py` | 242 | `objectiveCClasses` | `objectiveCClassesRead` |
| `tools/local/lib/machoreader.py` | 268 | `_readOnlyData` | `_readOnlyDataFind` |
| `tools/local/lib/machoreader.py` | 275 | `_className` | `_classNameRead` |
| `tools/local/lib/numbersapp.py` | 46 | `frameworkBinary` | `frameworkBinaryFind` |
| `tools/local/lib/numbersapp.py` | 70 | `localizedStrings` | `localizedStringsRead` |

## A function that does not open with a verb

| File | Line | Name | Now |
| --- | --- | --- | --- |
| `src/pybers/_engine/remapping.py` | 171 | `cellMap` | `mapCell` |
| `src/pybers/_engine/remapping.py` | 177 | `spillCut` | `isSpillCut` |
| `src/pybers/_engine/remapping.py` | 210 | `cellMap` | `mapCell` |
| `src/pybers/_engine/remapping.py` | 213 | `spillCut` | `isSpillCut` |
| `src/pybers/document/_theme.py` | 328 | `styleAdd` | `addStyle` |
| `src/pybers/document/sheets.py` | 1296 | `repoint` | `setStyle` |
| `src/pybers/formula/_dependencies.py` | 38 | `owner` | `findOwner` |
| `src/pybers/formula/_dependencies.py` | 50 | `size` | `findOwnerSize` |
| `src/pybers/style/_write.py` | 819 | `adopt` | `applyIdentifier` |
| `src/pybers/table/_edits.py` | 224 | `formatsCount` | `countFormats` |
| `src/pybers/table/_edits.py` | 240 | `styleFinish` | `applyRecordStyles` |
| `src/pybers/table/borders.py` | 322 | `keyFind` | `findEdgeKey` |
| `src/pybers/table/series.py` | 127 | `continueText` | `buildText` |
| `tests/golden/builders.py` | 282 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 295 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 553 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 594 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 603 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 617 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 636 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 645 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 654 | `mutate` | `updateDocument` |
| `tests/golden/builders.py` | 690 | `mutate` | `updateDocument` |
| `tests/test_check.py` | 273 | `raiseQuotingTheDocument` | `raiseQuotingTheDocument` |
| `tests/test_deps.py` | 51 | `version` | `readVersion` |
| `tests/test_json_form_schema.py` | 46 | `validateRef` | `listSchemaErrors` |
| `tests/test_merge_readiness.py` | 316 | `heading` | `renderHeading` |
| `tests/test_merge_readiness.py` | 386 | `gitStandIn` | `runGitStandIn` |
| `tests/test_merge_readiness_posting.py` | 186 | `answerPage` | `requestPage` |
| `tests/test_writer.py` | 274 | `failWritePackage` | `raiseWritePackage` |
| `tools/workflow/lib/dashboard.py` | 75 | `rank` | `sortTask` |
| `tools/workflow/lib/dashboard.py` | 119 | `clear` | `removeBlockerNote` |

## A verb and no noun

| File | Line | Name | Now |
| --- | --- | --- | --- |
| `src/pybers/document/sheets.py` | 826 | `compose` | `buildUpdatedStyle` |
| `src/pybers/document/sheets.py` | 854 | `compose` | `buildClearedStyle` |
| `src/pybers/formula/syntax.py` | 243 | `unquote` | `parseLiteral` |
| `src/pybers/formula/syntax.py` | 254 | `tokenize` | `parseTokens` |
| `src/pybers/interchange/_leaves.py` | 170 | `decode` | `decodeParsedLeaf` |
| `src/pybers/selection/matching.py` | 382 | `selectWithin` | `selectOwnerReferences` |
| `src/pybers/table/_edits.py` | 210 | `formatFor` | `findCachedFormatKey` |
| `src/pybers/table/_edits.py` | 219 | `formatOf` | `findKeyFormat` |
| `tests/golden/builders.py` | 865 | `apply` | `applyCellStyle` |
| `tests/golden/builders.py` | 900 | `apply` | `applyTableStyle` |
| `tests/golden/builders.py` | 1407 | `apply` | `applyParagraphStyle` |
| `tests/golden/builders.py` | 1512 | `apply` | `applyParagraphStyle` |
| `tests/measurements/116-seravek-probe.py` | 47 | `apply` | `applyParagraphStyle` |
| `tests/test_board_status.py` | 23 | `request` | `requestStandIn` |
| `tests/test_deps.py` | 108 | `refuse` | `raiseConnection` |
| `tests/test_merge_readiness.py` | 235 | `refuse` | `raiseNotFound` |
| `tests/test_merge_readiness.py` | 245 | `refuse` | `raiseServerError` |
| `tests/test_merge_readiness.py` | 338 | `summarize` | `renderChecks` |
| `tests/test_preflight.py` | 13 | `refuse` | `raiseBinary` |
| `tools/workflow/lib/standards.py` | 258 | `read` | `readFileText` |
| `tools/workflow/lib/standards.py` | 726 | `report` | `showFindings` |
| `tools/workflow/preflight.py` | 171 | `report` | `showGates` |

## A name ending in a preposition

| File | Line | Name | Now |
| --- | --- | --- | --- |
| `src/pybers/_persistence/index.py` | 127 | `typeOf` | `referenceTypeFind` |
| `src/pybers/_persistence/metadata.py` | 191 | `strongReferencesOf` | `strongReferencesRead` |
| `src/pybers/_persistence/metadata.py` | 251 | `externalFor` | `externalReferenceFind` |
| `src/pybers/_persistence/pool.py` | 74 | `keyFor` | `keySet` |
| `src/pybers/selection/matching.py` | 382 | `selectWithin` | `selectOwnerReferences` |
| `src/pybers/selection/selector.py` | 293 | `startsWith` | `matchesToken` |
| `src/pybers/table/_conditions.py` | 84 | `keyFor` | `keyMove` |
| `src/pybers/table/_edits.py` | 210 | `formatFor` | `findCachedFormatKey` |
| `src/pybers/table/_edits.py` | 219 | `formatOf` | `findKeyFormat` |
| `src/pybers/table/_tiles.py` | 317 | `rowFor` | `rowRead` |
| `src/pybers/table/_tiles.py` | 328 | `tileFor` | `tileRead` |
| `tests/test_cell_set_control.py` | 61 | `testRemovingASliderKeepsTheFormatItShowedThrough` | `testRemovingASliderKeepsTheFormatItShowed` |
| `tests/test_cell_text_literal.py` | 163 | `testTheLiteralGoldenHoldsWhatItClaimsTo` | `testTheLiteralGoldenHoldsItsClaims` |
| `tests/test_cell_value_kinds.py` | 295 | `testAChosenTextFormatGoesWithTheTextItWasChosenFor` | `testAChosenTextFormatStaysWithItsText` |
| `tests/test_cell_value_kinds.py` | 462 | `testTheKindGoldensHoldWhatTheyClaimTo` | `testTheKindGoldensHoldTheirClaims` |
| `tests/test_cell_value_text.py` | 57 | `testEveryValueReadsBackFromTheTextItIsWrittenAs` | `testEveryValueReadsBackFromItsWrittenText` |
| `tests/test_check.py` | 130 | `testTheEnvironmentReportsWhatPybersRunsOn` | `testTheEnvironmentReportsThePlatformPybersUses` |
| `tests/test_cli_show.py` | 162 | `testEveryFormatShowsAsTheTextFormItReadsBackFrom` | `testEveryFormatShowsAsATextFormItReadsBack` |
| `tests/test_cli_show.py` | 174 | `testEveryControlShowsAsTheTextFormItReadsBackFrom` | `testEveryControlShowsAsATextFormItReadsBack` |
| `tests/test_copy.py` | 322 | `testTheCopyGoldensHoldWhatTheyClaimTo` | `testTheCopyGoldensHoldTheirClaims` |
| `tests/test_currency.py` | 128 | `testAFormulasCurrencyResultReadsAsTheAmountItCameFrom` | `testAFormulasCurrencyResultReadsAsItsSourceAmount` |
| `tests/test_document_create.py` | 110 | `testACreatedSheetPrintsInTheResetWithFitToPageOff` | `testACreatedSheetPrintsInTheResetWithoutFitToPage` |
| `tests/test_document_create.py` | 333 | `testACreatedArchiveCarriesTheVersionNumbersWritesItsTypeAt` | `testACreatedArchiveCarriesTheVersionNumbersWritesForItsType` |
| `tests/test_document_region.py` | 55 | `testADocumentReportsTheLocaleNumbersSavedItUnder` | `testADocumentReportsTheLocaleNumbersSavedIt` |
| `tests/test_document_region.py` | 134 | `testARefusalSuggestsRegionsOfTheLanguageAskedFor` | `testARejectionSuggestsRegionsOfTheRequestedLanguage` |
| `tests/test_fill.py` | 442 | `testTheFillGoldensHoldWhatTheyClaimTo` | `testTheFillGoldensHoldTheirClaims` |
| `tests/test_fill.py` | 629 | `testTheSeriesGoldensHoldWhatTheyClaimTo` | `testTheSeriesGoldensHoldTheirClaims` |
| `tests/test_format_refcounts.py` | 328 | `test_aNewCellNamesNoFormatOfTheSiblingItIsShapedFrom` | `testANewCellNamesNoFormatOfItsShapingSibling` |
| `tests/test_format_refcounts.py` | 349 | `test_aBorrowedShapeKeepsNoFormatOfTheCellItCameFrom` | `testABorrowedShapeKeepsNoFormatOfItsSourceCell` |
| `tests/test_formula_nodes.py` | 592 | `testTheGoldenFilesHoldWhatTheyClaimTo` | `testTheGoldenFilesHoldTheirClaims` |
| `tests/test_formula_nodes.py` | 774 | `testTheAttachGoldenHoldsWhatItClaimsTo` | `testTheAttachGoldenHoldsItsClaims` |
| `tests/test_formula_text.py` | 136 | `testTheLeadingEqualsIsOptionalOnTheWayIn` | `testTheLeadingEqualsIsOptionalWhenParsing` |
| `tests/test_formula_text.py` | 157 | `testAStoredFormulaRendersAsTheTextItWasTypedFrom` | `testAStoredFormulaRendersAsItsTypedText` |
| `tests/test_formula_text.py` | 750 | `testTheAuthoredGoldenHoldsWhatItClaimsTo` | `testTheAuthoredGoldenHoldsItsClaims` |
| `tests/test_formula_text.py` | 907 | `testAListNodeEnclosingMoreThanOneValueIsRefusedRatherThanGuessedAt` | `testAListNodeEnclosingMoreThanOneValueIsRejectedRatherThanGuessed` |
| `tests/test_formula_text.py` | 924 | `testBracketedTextParsesBackToTheNodesItRenderedFrom` | `testBracketedTextParsesBackToItsSourceNodes` |
| `tests/test_formula_text.py` | 952 | `testTheBracketGoldenHoldsWhatItClaimsTo` | `testTheBracketGoldenHoldsItsClaims` |
| `tests/test_json_form_values.py` | 145 | `testAFieldOutsideEqualityIsLeftOut` | `testAFieldOutsideEqualityIsOmitted` |
| `tests/test_merge_multi_row.py` | 62 | `testTheFixtureHoldsExactlyTheThreeMergesItWasMadeWith` | `testTheFixtureHoldsExactlyItsThreeMadeMerges` |
| `tests/test_model.py` | 78 | `testAnErrorKeepsTheBuiltinItAlreadyAnsweredTo` | `testAnErrorKeepsTheBuiltinItAlreadyAnswered` |
| `tests/test_named_styles_read.py` | 103 | `testDeletedStyleLeftInTheStylesheetIsPassedOver` | `testDeletedStyleLeftInTheStylesheetIsSkipped` |
| `tests/test_persistence_index.py` | 117 | `testACreatedArchiveReadsAsTheBodyItWasCreatedWith` | `testACreatedArchiveReadsAsItsCreatedBody` |
| `tests/test_persistence_index.py` | 129 | `testACreatedComponentRootReadsAsTheBodyItWasCreatedWith` | `testACreatedComponentRootReadsAsItsCreatedBody` |
| `tests/test_persistence_iwa.py` | 126 | `test_anEditedBodyIsWhatComesBackOut` | `testAnEditedBodyIsWhatReadsBack` |
| `tests/test_pr_checks.py` | 139 | `runReadyAgainst` | `runReadyCommand` |
| `tests/test_pr_close.py` | 31 | `runCloseOf` | `runCloseCommand` |
| `tests/test_pr_logs.py` | 43 | `runLogsOf` | `runLogsCommand` |
| `tests/test_pr_merge.py` | 44 | `runMergeOf` | `runMergeCommand` |
| `tests/test_pr_rerun.py` | 32 | `runRerunOf` | `runRerunCommand` |
| `tests/test_references.py` | 90 | `findLocationAt` | `findCellLocation` |
| `tests/test_references.py` | 128 | `testTableForFindsATableByTheIdentityAFormulaNamesItBy` | `testTableFindFindsATableByTheIdentityAFormulaSpecifies` |
| `tests/test_references.py` | 395 | `testTheRetargetGoldenHoldsWhatItClaimsTo` | `testTheRetargetGoldenHoldsItsClaims` |
| `tests/test_references.py` | 431 | `testACrossTableReferenceSurvivesRenamingTheTableItPointsAt` | `testACrossTableReferenceSurvivesRenamingItsTable` |
| `tests/test_references.py` | 496 | `testATuiFollowsAReferenceToTheCellItPointsAt` | `testATuiFollowsAReferenceToItsCell` |
| `tests/test_references.py` | 555 | `testShiftingKeepsTheTableAReferencePointsAt` | `testShiftingKeepsTheTableAReferenceSelects` |
| `tests/test_table_add.py` | 74 | `testATableIsAddedToItsSheetWithTheSizeAskedFor` | `testATableIsAddedToItsSheetWithTheRequestedSize` |
| `tests/test_table_band.py` | 81 | `testABandKeepsItsColorThroughASaveAndWhenTurnedOff` | `testABandKeepsItsColorThroughASaveAndWhenHidden` |
| `tests/test_table_style.py` | 39 | `readTableStyleOf` | `readTableLines` |
| `tests/test_text_transform.py` | 102 | `testSyntheticSmallCapsAloneIsCarriedThrough` | `testSyntheticSmallCapsAloneIsPreserved` |
| `tests/test_typeface_files.py` | 111 | `testHiddenFaceIsLeftOut` | `testHiddenFaceIsOmitted` |
| `tests/test_writer.py` | 208 | `test_savingWithNoPathWritesBackWhereTheDocumentCameFrom` | `testSavingWithNoPathWritesBackToTheDocumentsPath` |
| `tests/test_writer.py` | 494 | `test_theGoldenFileHoldsWhatItClaimsTo` | `testTheGoldenFileHoldsItsClaims` |
| `tests/test_writer.py` | 512 | `test_theMultiSheetGoldenHoldsWhatItClaimsTo` | `testTheMultiSheetGoldenHoldsItsClaims` |
| `tests/test_writer.py` | 761 | `test_theMergeGoldensHoldWhatTheyClaimTo` | `testTheMergeGoldensHoldTheirClaims` |
| `tests/test_writer.py` | 937 | `test_theCreatedRowGoldenHoldsWhatItClaimsTo` | `testTheCreatedRowGoldenHoldsItsClaims` |
| `tests/test_writer.py` | 975 | `readRecordAt` | `readCellRecord` |
| `tests/test_writer.py` | 1125 | `test_writingIntoAnEmptyCellLeavesTheCellItsShapeCameFrom` | `testWritingIntoAnEmptyCellLeavesItsShapeSourceUnchanged` |
| `tools/local/lib/machoreader.py` | 196 | `pointerAt` | `pointerRead` |
| `tools/local/lib/machoreader.py` | 203 | `stringAt` | `stringRead` |
| `tools/local/lib/machoreader.py` | 214 | `constantStringAt` | `constantStringRead` |
| `tools/workflow/lib/github.py` | 499 | `addBlockedBy` | `addBlocker` |
| `tools/workflow/lib/github.py` | 514 | `removeBlockedBy` | `removeBlocker` |

## An underscore other than a leading one

| File | Line | Name | Now |
| --- | --- | --- | --- |
| `tests/test_addressing.py` | 65 | `test_aReferenceIsBuiltFromAStringOrFromARowAndColumn` | `testAReferenceIsBuiltFromAStringOrFromARowAndColumn` |
| `tests/test_addressing.py` | 73 | `test_aColumnSurvivesTheBase26Boundary` | `testAColumnSurvivesTheBase26Boundary` |
| `tests/test_addressing.py` | 78 | `test_theBase26BoundaryIsWhereItIsClaimedToBe` | `testTheBase26BoundaryIsWhereItIsClaimedToBe` |
| `tests/test_addressing.py` | 90 | `test_everyAddressInEveryDocumentSurvivesTheRoundTrip` | `testEveryAddressInEveryDocumentSurvivesTheRoundTrip` |
| `tests/test_addressing.py` | 101 | `test_aCoordinateBelowOneIsRejectedAtConstruction` | `testACoordinateBelowOneIsRejectedAtConstruction` |
| `tests/test_addressing.py` | 114 | `test_eachLockingMarkerParsesToItsOwnAxis` | `testEachLockingMarkerParsesToItsOwnAxis` |
| `tests/test_addressing.py` | 123 | `test_theFourLockingsOfOneCellAreFourDifferentReferences` | `testTheFourLockingsOfOneCellAreFourDifferentReferences` |
| `tests/test_addressing.py` | 135 | `test_aRangeIsBuiltFromAStringOrFromTwoReferences` | `testARangeIsBuiltFromAStringOrFromTwoReferences` |
| `tests/test_addressing.py` | 142 | `test_twoOppositeCornersBoundTheSameRectangleEitherWayRound` | `testTwoOppositeCornersBoundTheSameRectangleEitherWayRound` |
| `tests/test_addressing.py` | 150 | `test_aRangeReportsItsSpansAndWhatItCovers` | `testARangeReportsItsSpansAndWhatItCovers` |
| `tests/test_addressing.py` | 161 | `test_arangeYieldsEveryCellItCoversInRowMajorOrder` | `testArangeYieldsEveryCellItCoversInRowMajorOrder` |
| `tests/test_addressing.py` | 166 | `test_aRangeRoundTripsThroughItsWrittenForm` | `testARangeRoundTripsThroughItsWrittenForm` |
| `tests/test_addressing.py` | 176 | `test_aRangeNamesItsTableAsFarAsItsTextDoes` | `testARangeNamesItsTableAsFarAsItsTextDoes` |
| `tests/test_addressing.py` | 183 | `test_aRangeNamingATableDiffersFromOneNamingNone` | `testARangeNamingATableDiffersFromOneNamingNone` |
| `tests/test_addressing.py` | 189 | `test_aWholeColumnAndAWholeRowAreUnboundedOnTheOtherAxis` | `testAWholeColumnAndAWholeRowAreUnboundedOnTheOtherAxis` |
| `tests/test_addressing.py` | 203 | `test_anUnboundedRangeIsNotABoundedOneOverTheSameCells` | `testAnUnboundedRangeIsNotABoundedOneOverTheSameCells` |
| `tests/test_addressing.py` | 211 | `test_anUnboundedRangeCannotBeWalkedUntilItIsBounded` | `testAnUnboundedRangeCannotBeWalkedUntilItIsBounded` |
| `tests/test_addressing.py` | 218 | `test_aSpanOfWholeColumnsOrWholeRowsParsesAndReEmits` | `testASpanOfWholeColumnsOrWholeRowsParsesAndReEmits` |
| `tests/test_addressing.py` | 223 | `test_aRangeUnboundedOnBothAxesIsRefused` | `testARangeUnboundedOnBothAxesIsRejected` |
| `tests/test_addressing.py` | 230 | `test_aCommaSeparatedListParsesInTheOrderWritten` | `testACommaSeparatedListParsesInTheOrderWritten` |
| `tests/test_addressing.py` | 238 | `test_aListKeepsAnOrderThatIsNotSorted` | `testAListKeepsAnOrderThatIsNotSorted` |
| `tests/test_addressing.py` | 247 | `test_aTableTakesAnAddressAndNotARowAndColumnPair` | `testATableTakesAnAddressAndNotARowAndColumnPair` |
| `tests/test_addressing.py` | 258 | `test_aTableAcceptsBothFormsOfAnAddress` | `testATableAcceptsBothFormsOfAnAddress` |
| `tests/test_addressing.py` | 264 | `test_aTableSelectsARangeAsOneRangeNamingIt` | `testATableSelectsARangeAsOneRangeNamingIt` |
| `tests/test_addressing.py` | 271 | `test_aConditionSelectsEachCellARangeCovers` | `testAConditionSelectsEachCellARangeCovers` |
| `tests/test_addressing.py` | 277 | `test_aSelectorGivenToATableNamesItsCellsAlone` | `testASelectorGivenToATableNamesItsCellsAlone` |
| `tests/test_addressing.py` | 283 | `test_aTableSelectsEveryGroupOfAList` | `testATableSelectsEveryGroupOfAList` |
| `tests/test_addressing.py` | 290 | `test_anUnboundedRangeIsBoundedByTheTablesOwnExtent` | `testAnUnboundedRangeIsBoundedByTheTablesOwnExtent` |
| `tests/test_addressing.py` | 301 | `test_aRangeReachingPastTheGridIsRefusedByItsOwnName` | `testARangeReachingPastTheGridIsRejectedByItsOwnName` |
| `tests/test_addressing.py` | 310 | `test_aTableWithNoDeclaredGridHasNoExtentAndHoldsNoCells` | `testATableWithNoDeclaredGridHasNoExtentAndHoldsNoCells` |
| `tests/test_addressing.py` | 318 | `test_anExtentIsTheDeclaredGridAndNotWhatTheCellsReach` | `testAnExtentIsTheDeclaredGridAndNotWhatTheCellsReach` |
| `tests/test_addressing.py` | 330 | `test_aMergeExpressesItsExtentAsARange` | `testAMergeExpressesItsExtentAsARange` |
| `tests/test_addressing.py` | 338 | `test_aMergeCannotBeUnbounded` | `testAMergeCannotBeUnbounded` |
| `tests/test_addressing.py` | 352 | `test_aCellSwallowedByAMergeIsNotAddressable` | `testACellSwallowedByAMergeIsNotAddressable` |
| `tests/test_addressing.py` | 365 | `test_aRangeAcrossAMergeYieldsItsAnchorOnce` | `testARangeAcrossAMergeYieldsItsAnchorOnce` |
| `tests/test_addressing.py` | 377 | `test_mergeFindStillTellsACoveredCellFromAnEmptyOne` | `testMergeFindStillTellsACoveredCellFromAnEmptyOne` |
| `tests/test_addressing.py` | 389 | `test_anInvalidAddressIsRefusedByName` | `testAnInvalidAddressIsRejectedByName` |
| `tests/test_addressing.py` | 395 | `test_anEmptyRangeInAListIsRefused` | `testAnEmptyRangeInAListIsRejected` |
| `tests/test_addressing.py` | 400 | `test_thereIsOneConversionBetweenAColumnLetterAndAColumnNumber` | `testThereIsOneConversionBetweenAColumnLetterAndAColumnNumber` |
| `tests/test_addressing.py` | 416 | `test_aColumnLabelInsideTheLimitStillConverts` | `testAColumnLabelInsideTheLimitStillConverts` |
| `tests/test_addressing.py` | 422 | `test_aColumnLabelPastTheLimitIsRefusedRatherThanConverted` | `testAColumnLabelPastTheLimitIsRejectedRatherThanConverted` |
| `tests/test_addressing.py` | 432 | `test_anAddressPastEitherLimitIsRefusedAtConstruction` | `testAnAddressPastEitherLimitIsRejectedAtConstruction` |
| `tests/test_addressing.py` | 440 | `test_theLastAddressATableCanHoldIsStillAccepted` | `testTheLastAddressATableCanHoldIsStillAccepted` |
| `tests/test_addressing.py` | 445 | `test_aRangeEndpointPastTheRowLimitIsRefusedNamingWhatWasWritten` | `testARangeEndpointPastTheRowLimitIsRejectedNamingWhatWasWritten` |
| `tests/test_addressing.py` | 451 | `test_theTwoColumnConversionsAgreeOnWhichColumnsExist` | `testTheTwoColumnConversionsAgreeOnWhichColumnsExist` |
| `tests/test_addressing.py` | 465 | `test_aRangeBuiltFromAxesIsBoundedLikeOneParsedFromText` | `testARangeBuiltFromAxesIsBoundedLikeOneParsedFromText` |
| `tests/test_cell_borders.py` | 41 | `test_a_cell_with_no_border_reads_none_on_every_side` | `testACellWithNoBorderReadsNoneOnEverySide` |
| `tests/test_cell_borders.py` | 45 | `test_an_outer_side_is_stored_on_the_selected_cell_alone` | `testAnOuterSideIsStoredOnTheSelectedCellAlone` |
| `tests/test_cell_borders.py` | 52 | `test_an_inner_line_is_stored_on_both_facing_sides` | `testAnInnerLineIsStoredOnBothFacingSides` |
| `tests/test_cell_borders.py` | 58 | `test_two_facing_strokes_that_differ_are_reported` | `testTwoFacingStrokesThatDifferAreReported` |
| `tests/test_cell_borders.py` | 66 | `test_a_row_added_above_a_border_moves_it_before_any_save` | `testARowAddedAboveABorderMovesItBeforeAnySave` |
| `tests/test_cell_borders.py` | 74 | `test_a_removed_row_takes_its_borders_with_it` | `testARemovedRowTakesItsBordersWithIt` |
| `tests/test_cell_borders.py` | 80 | `test_a_moved_block_carries_its_borders` | `testAMovedBlockCarriesItsBorders` |
| `tests/test_cell_borders.py` | 90 | `test_a_copied_block_draws_its_borders_at_both` | `testACopiedBlockDrawsItsBordersAtBoth` |
| `tests/test_cell_borders.py` | 99 | `test_borders_read_the_same_after_a_save` | `testBordersReadTheSameAfterASave` |
| `tests/test_cell_borders.py` | 113 | `test_two_tables_differing_only_in_a_border_are_unequal` | `testTwoTablesDifferingOnlyInABorderAreUnequal` |
| `tests/test_cell_borders.py` | 125 | `test_a_row_added_at_a_seam_numbers_split_takes_no_border` | `testARowAddedAtASeamNumbersSplitTakesNoBorder` |
| `tests/test_cell_borders.py` | 134 | `test_a_row_added_inside_one_run_continues_it` | `testARowAddedInsideOneRunContinuesIt` |
| `tests/test_cell_borders_set.py` | 68 | `test_each_position_draws_the_sides_numbers_drew` | `testEachPositionDrawsTheSidesNumbersDrew` |
| `tests/test_cell_borders_set.py` | 90 | `test_each_line_style_stores_the_stroke_numbers_stored` | `testEachLineStyleStoresTheStrokeNumbersStored` |
| `tests/test_cell_borders_set.py` | 104 | `test_an_outer_side_is_written_to_the_neighbor_facing_it` | `testAnOuterSideIsWrittenToTheNeighborFacingIt` |
| `tests/test_cell_borders_set.py` | 113 | `test_hidden_states_an_empty_stroke_and_none_removes_both_sides` | `testHiddenStatesAnEmptyStrokeAndNoneRemovesBothSides` |
| `tests/test_cell_borders_set.py` | 128 | `test_drawing_what_a_block_already_holds_reports_no_change` | `testDrawingWhatABlockAlreadyHoldsReportsNoChange` |
| `tests/test_cell_borders_set.py` | 139 | `test_a_later_border_prevails_by_its_order` | `testALaterBorderPrevailsByItsOrder` |
| `tests/test_cell_borders_set.py` | 148 | `test_borders_drawn_on_a_created_table_survive_a_save` | `testBordersDrawnOnACreatedTableSurviveASave` |
| `tests/test_cell_borders_set.py` | 176 | `test_a_border_numbers_cannot_draw_is_refused_before_anything_changes` | `testABorderNumbersCannotDrawIsRejectedBeforeAnythingChanges` |
| `tests/test_cell_borders_set.py` | 187 | `test_a_merge_on_a_tables_first_row_is_bordered_along_its_top` | `testAMergeOnATablesFirstRowIsBorderedAlongItsTop` |
| `tests/test_cell_borders_set.py` | 196 | `test_a_moved_cell_takes_the_facing_sides_its_border_wrote` | `testAMovedCellTakesTheFacingSidesItsBorderWrote` |
| `tests/test_cell_borders_set.py` | 209 | `test_a_move_leaves_a_side_a_neighbor_drew_for_itself` | `testAMoveLeavesASideANeighborDrewForItself` |
| `tests/test_document.py` | 45 | `test_thereAreDocumentsToReadAtAll` | `testThereAreDocumentsToReadAtAll` |
| `tests/test_document.py` | 50 | `test_aDocumentInNeitherDirectoryFailsRatherThanSkipping` | `testADocumentInNeitherDirectoryFailsRatherThanSkipping` |
| `tests/test_document.py` | 58 | `test_aDocumentInBothDirectoriesFails` | `testADocumentInBothDirectoriesFails` |
| `tests/test_document.py` | 71 | `test_everyDocumentOpensWithoutRaising` | `testEveryDocumentOpensWithoutRaising` |
| `tests/test_document.py` | 78 | `test_sheetsComeBackInOrderWithTheirTabNames` | `testSheetsComeBackInOrderWithTheirTabNames` |
| `tests/test_document.py` | 91 | `test_aSheetYieldsEveryTableItHolds` | `testASheetYieldsEveryTableItHolds` |
| `tests/test_document.py` | 97 | `test_aSheetWithNoTableYieldsNone` | `testASheetWithNoTableYieldsNone` |
| `tests/test_document.py` | 104 | `test_anAbsentCellReadsAsEmptyRatherThanRaising` | `testAnAbsentCellReadsAsEmptyRatherThanRaising` |
| `tests/test_document.py` | 112 | `test_aCellOutsideTheDeclaredGridIsRefused` | `testACellOutsideTheDeclaredGridIsRejected` |
| `tests/test_document.py` | 121 | `test_readingAnAbsentCellDoesNotDisturbItsNeighbors` | `testReadingAnAbsentCellDoesNotDisturbItsNeighbors` |
| `tests/test_document.py` | 128 | `test_rowsAndColumnsCountFromOne` | `testRowsAndColumnsCountFromOne` |
| `tests/test_document.py` | 136 | `test_columnLabelsAndNumbersAgreeAcrossTheBase26Boundary` | `testColumnLabelsAndNumbersAgreeAcrossTheBase26Boundary` |
| `tests/test_document.py` | 145 | `test_aLockedReferenceAddressesTheSameCellAndIsNotTheSameReference` | `testALockedReferenceAddressesTheSameCellAndIsNotTheSameReference` |
| `tests/test_document.py` | 156 | `test_aCellKnowsItsOwnReference` | `testACellKnowsItsOwnReference` |
| `tests/test_document.py` | 163 | `test_everyValueTypeDecodesAsTheMeasurementLabelsIt` | `testEveryValueTypeDecodesAsTheMeasurementLabelsIt` |
| `tests/test_document.py` | 181 | `test_aCurrencyAmountReadsAsAnExactDecimal` | `testACurrencyAmountReadsAsAnExactDecimal` |
| `tests/test_document.py` | 187 | `test_numbersAreDecimalAndNeverFloat` | `testNumbersAreDecimalAndNeverFloat` |
| `tests/test_document.py` | 194 | `test_aValueRoundTripsThroughStringWithNoDigitsGainedOrLost` | `testAValueRoundTripsThroughStringWithNoDigitsGainedOrLost` |
| `tests/test_document.py` | 203 | `test_aFormulaCellExposesItsCachedResult` | `testAFormulaCellExposesItsCachedResult` |
| `tests/test_document.py` | 216 | `test_mergesComeBackFromTheMergeStore` | `testMergesComeBackFromTheMergeStore` |
| `tests/test_document.py` | 227 | `test_theUnmergedTwinReportsNoMerges` | `testTheUnmergedTwinReportsNoMerges` |
| `tests/test_document.py` | 232 | `test_aCoveredCellIsDistinguishableFromAnEmptyOne` | `testACoveredCellIsDistinguishableFromAnEmptyOne` |
| `tests/test_document.py` | 246 | `test_aCoveredCellIsNotAddressableAndLeavesNoRecord` | `testACoveredCellIsNotAddressableAndLeavesNoRecord` |
| `tests/test_document.py` | 259 | `test_everyCellOfEveryTableReads` | `testEveryCellOfEveryTableReads` |
| `tests/test_document.py` | 268 | `test_aMultiTileTableKeepsItsRowsInOrder` | `testAMultiTileTableKeepsItsRowsInOrder` |
| `tests/test_document.py` | 283 | `test_astralCharactersSurviveTheRead` | `testAstralCharactersSurviveTheRead` |
| `tests/test_format_refcounts.py` | 156 | `test_theCountedSlotsReproduceEveryFormatRefcountNumbersWrote` | `testTheCountedSlotsReproduceEveryFormatRefcountNumbersWrote` |
| `tests/test_format_refcounts.py` | 177 | `test_everyRecordNumbersWroteDisplaysAKindItHolds` | `testEveryRecordNumbersWroteDisplaysAKindItHolds` |
| `tests/test_format_refcounts.py` | 195 | `test_textWrittenIntoSeveralCellsCountsEachOne` | `testTextWrittenIntoSeveralCellsCountsEachOne` |
| `tests/test_format_refcounts.py` | 212 | `test_theFirstTextInATableCountsEveryCellItReaches` | `testTheFirstTextInATableCountsEveryCellItReaches` |
| `tests/test_format_refcounts.py` | 227 | `test_numbersWrittenIntoACreatedTableCountEachOne` | `testNumbersWrittenIntoACreatedTableCountEachOne` |
| `tests/test_format_refcounts.py` | 243 | `test_aNumberBecomingTextReleasesItsNumberFormat` | `testANumberBecomingTextReleasesItsNumberFormat` |
| `tests/test_format_refcounts.py` | 261 | `test_textBecomingANumberReleasesTheTextFormat` | `testTextBecomingANumberReleasesTheTextFormat` |
| `tests/test_format_refcounts.py` | 276 | `test_aFormatNoWrittenCellNamesKeepsTheCountItHad` | `testAFormatNoWrittenCellNamesKeepsTheCountItHad` |
| `tests/test_format_refcounts.py` | 305 | `test_aCellNamingAFormatItsTableDoesNotHoldIsRefused` | `testACellNamingAFormatItsTableDoesNotHoldIsRejected` |
| `tests/test_format_refcounts.py` | 328 | `test_aNewCellNamesNoFormatOfTheSiblingItIsShapedFrom` | `testANewCellNamesNoFormatOfItsShapingSibling` |
| `tests/test_format_refcounts.py` | 349 | `test_aBorrowedShapeKeepsNoFormatOfTheCellItCameFrom` | `testABorrowedShapeKeepsNoFormatOfItsSourceCell` |
| `tests/test_format_refcounts.py` | 364 | `test_theRetypedGoldenCountsEveryFormatByItsCells` | `testTheRetypedGoldenCountsEveryFormatByItsCells` |
| `tests/test_format_refcounts.py` | 375 | `test_aWrittenCellDisplaysTheKindItsValueIs` | `testAWrittenCellDisplaysTheKindItsValueIs` |
| `tests/test_format_refcounts.py` | 387 | `test_theFirstTextInATableDisplaysAsTextWhateverItsFormatKey` | `testTheFirstTextInATableDisplaysAsTextWhateverItsFormatKey` |
| `tests/test_format_refcounts.py` | 399 | `test_aNumberInACreatedTableDisplaysAsANumberWhateverItsFormatKey` | `testANumberInACreatedTableDisplaysAsANumberWhateverItsFormatKey` |
| `tests/test_format_refcounts.py` | 426 | `test_aGoldenThatWroteCellsDisplaysKindsAndCountsCells` | `testAGoldenThatWroteCellsDisplaysKindsAndCountsCells` |
| `tests/test_format_refcounts.py` | 451 | `test_aSpentFormatKeepsItsKeyRetired` | `testASpentFormatKeepsItsKeyRetired` |
| `tests/test_format_refcounts.py` | 462 | `test_aFormatACellStillNamesIsKeptWhenItsCountSaysOtherwise` | `testAFormatACellStillNamesIsKeptWhenItsCountSaysOtherwise` |
| `tests/test_format_refcounts.py` | 484 | `test_aMergeReleasesTheFormatsOfTheRecordsItRemoves` | `testAMergeReleasesTheFormatsOfTheRecordsItRemoves` |
| `tests/test_format_refcounts.py` | 558 | `test_theCountedStringsAndStylesReproduceEveryListNumbersWrote` | `testTheCountedStringsAndStylesReproduceEveryListNumbersWrote` |
| `tests/test_format_refcounts.py` | 570 | `test_aMergeReleasesTheStringOfTheTextRecordItRemoves` | `testAMergeReleasesTheStringOfTheTextRecordItRemoves` |
| `tests/test_format_refcounts.py` | 585 | `test_aMergeReleasesTheStylesOfTheRecordItRemoves` | `testAMergeReleasesTheStylesOfTheRecordItRemoves` |
| `tests/test_format_refcounts.py` | 598 | `test_aStringNothingNamesIsRemovedWithItsKeyRetired` | `testAStringNothingNamesIsRemovedWithItsKeyRetired` |
| `tests/test_format_refcounts.py` | 611 | `test_aStringACellStillNamesIsKeptWhenItsCountSaysOtherwise` | `testAStringACellStillNamesIsKeptWhenItsCountSaysOtherwise` |
| `tests/test_format_refcounts.py` | 639 | `test_textWrittenLaterInTheSaveSharesAStringReleasedEarlier` | `testTextWrittenLaterInTheSaveSharesAStringReleasedEarlier` |
| `tests/test_format_refcounts.py` | 681 | `test_aMergeReleasesTheFormulaOfACellItCoversAndDeregistersIt` | `testAMergeReleasesTheFormulaOfACellItCoversAndDeregistersIt` |
| `tests/test_format_refcounts.py` | 697 | `test_aMergeReleasesTheRichTextOfACellItCovers` | `testAMergeReleasesTheRichTextOfACellItCovers` |
| `tests/test_format_refcounts.py` | 707 | `test_theMergedOverFormulaGoldenCountsItsPoolsAndDropsTheFormula` | `testTheMergedOverFormulaGoldenCountsItsPoolsAndDropsTheFormula` |
| `tests/test_generated.py` | 26 | `test_thereIsAGeneratedTreeAtAll` | `testThereIsAGeneratedTreeAtAll` |
| `tests/test_generated.py` | 31 | `test_everyGeneratedModuleHasATypeStub` | `testEveryGeneratedModuleHasATypeStub` |
| `tests/test_generated.py` | 42 | `test_everyTypeStubHasAGeneratedModule` | `testEveryTypeStubHasAGeneratedModule` |
| `tests/test_lines_scenarios.py` | 54 | `test_every_edit_keeps_a_tables_lines_through_a_save` | `testEveryEditKeepsATablesLinesThroughASave` |
| `tests/test_lines_scenarios.py` | 69 | `test_a_script_author_draws_a_budgets_lines` | `testAScriptAuthorDrawsABudgetsLines` |
| `tests/test_lines_scenarios.py` | 89 | `test_a_command_draws_and_reads_a_tables_lines` | `testACommandDrawsAndReadsATablesLines` |
| `tests/test_merge.py` | 35 | `test_aMergeIsReportedForEveryPositionItCovers` | `testAMergeIsReportedForEveryPositionItCovers` |
| `tests/test_merge.py` | 46 | `test_aMergeAcrossRowsAndColumnsCoversTheWholeBlock` | `testAMergeAcrossRowsAndColumnsCoversTheWholeBlock` |
| `tests/test_merge.py` | 58 | `test_theCoveredCellsAreRemovedFromTheTable` | `testTheCoveredCellsAreRemovedFromTheTable` |
| `tests/test_merge.py` | 72 | `test_theAnchorKeepsItsValueAndTheCoveredCellsLoseTheirs` | `testTheAnchorKeepsItsValueAndTheCoveredCellsLoseTheirs` |
| `tests/test_merge.py` | 85 | `test_aCoveredCellCannotBeReachedThroughTheTable` | `testACoveredCellCannotBeReachedThroughTheTable` |
| `tests/test_merge.py` | 96 | `test_unmergingReturnsTheBlockToOrdinaryCells` | `testUnmergingReturnsTheBlockToOrdinaryCells` |
| `tests/test_merge.py` | 107 | `test_aCoveredValueDoesNotComeBack` | `testACoveredValueDoesNotComeBack` |
| `tests/test_merge.py` | 121 | `test_unmergingTakesAnyCellOfTheBlock` | `testUnmergingTakesAnyCellOfTheBlock` |
| `tests/test_merge.py` | 129 | `test_unmergingWhereThereIsNoMergeIsRefused` | `testUnmergingWhereThereIsNoMergeIsRejected` |
| `tests/test_merge.py` | 137 | `test_aMergeOverlappingAnotherIsRefused` | `testAMergeOverlappingAnotherIsRejected` |
| `tests/test_merge.py` | 145 | `test_aRefusedMergeLeavesTheTableExactlyAsItWas` | `testARejectedMergeLeavesTheTableExactlyAsItWas` |
| `tests/test_merge.py` | 160 | `test_twoMergesThatDoNotTouchAreBothKept` | `testTwoMergesThatDoNotTouchAreBothKept` |
| `tests/test_merge.py` | 182 | `test_aMergeThatCannotBeABlockIsRefused` | `testAMergeThatCannotBeABlockIsRejected` |
| `tests/test_merge.py` | 194 | `test_aRefusedMergeAddsNothing` | `testARejectedMergeAddsNothing` |
| `tests/test_merge.py` | 203 | `test_theTwinMeasurementsAgreeOnWhatAMergeDiscarded` | `testTheTwinMeasurementsAgreeOnWhatAMergeDiscarded` |
| `tests/test_navigation.py` | 36 | `test_aSheetComesBackByNameAndByPosition` | `testASheetComesBackByNameAndByPosition` |
| `tests/test_navigation.py` | 43 | `test_aTableComesBackByNameAndByPosition` | `testATableComesBackByNameAndByPosition` |
| `tests/test_navigation.py` | 50 | `test_positionCountsFromOne` | `testPositionCountsFromOne` |
| `tests/test_navigation.py` | 58 | `test_theListsRemainSoAnOrdinaryLoopStillWorks` | `testTheListsRemainSoAnOrdinaryLoopStillWorks` |
| `tests/test_navigation.py` | 70 | `test_neitherANameNorAPositionIsRefusedRatherThanCoerced` | `testNeitherANameNorAPositionIsRejectedRatherThanCoerced` |
| `tests/test_navigation.py` | 81 | `test_positionIsThePlaceInTheFilesOwnList` | `testPositionIsThePlaceInTheFilesOwnList` |
| `tests/test_navigation.py` | 99 | `test_anAbsentSheetNameIsReportedWithWhatIsPresent` | `testAnAbsentSheetNameIsReportedWithWhatIsPresent` |
| `tests/test_navigation.py` | 109 | `test_anAbsentTableNameIsReportedWithWhatIsPresent` | `testAnAbsentTableNameIsReportedWithWhatIsPresent` |
| `tests/test_navigation.py` | 118 | `test_aPositionBeyondTheEndSaysHowManyThereAre` | `testAPositionBeyondTheEndSaysHowManyThereAre` |
| `tests/test_navigation.py` | 125 | `test_askingAnEmptyContainerSaysNothingIsPresent` | `testAskingAnEmptyContainerSaysNothingIsPresent` |
| `tests/test_navigation.py` | 135 | `test_aTableNameMatchesRegardlessOfCase` | `testATableNameMatchesRegardlessOfCase` |
| `tests/test_navigation.py` | 143 | `test_aSheetNameMatchesExactly` | `testASheetNameMatchesExactly` |
| `tests/test_navigation.py` | 156 | `test_twoSheetsSharingANameSelectNeither` | `testTwoSheetsSharingANameSelectNeither` |
| `tests/test_navigation.py` | 167 | `test_twoTablesSharingANameSelectNeither` | `testTwoTablesSharingANameSelectNeither` |
| `tests/test_navigation.py` | 177 | `test_theIterationTakesSheetsThenTablesThenRowsThenColumns` | `testTheIterationTakesSheetsThenTablesThenRowsThenColumns` |
| `tests/test_navigation.py` | 196 | `test_theIterationTakesTablesInSheetOrder` | `testTheIterationTakesTablesInSheetOrder` |
| `tests/test_navigation.py` | 209 | `test_aCellArrivesWithTheTableAndSheetHoldingIt` | `testACellArrivesWithTheTableAndSheetHoldingIt` |
| `tests/test_navigation.py` | 226 | `test_theYieldedCellIsTheTablesOwnCellAndNotACopy` | `testTheYieldedCellIsTheTablesOwnCellAndNotACopy` |
| `tests/test_navigation.py` | 234 | `test_theIterationCoversStoredCellsAndNotAnEmptyRectangle` | `testTheIterationCoversStoredCellsAndNotAnEmptyRectangle` |
| `tests/test_navigation.py` | 247 | `test_aDocumentWithNoTablesYieldsNothing` | `testADocumentWithNoTablesYieldsNothing` |
| `tests/test_navigation.py` | 255 | `test_everyDocumentYieldsEveryCellItStores` | `testEveryDocumentYieldsEveryCellItStores` |
| `tests/test_navigation.py` | 268 | `test_theIterationDrivesAnEditThatSurvivesAReopen` | `testTheIterationDrivesAnEditThatSurvivesAReopen` |
| `tests/test_persistence_compression.py` | 56 | `test_incompressibleInputOfEveryTagBoundaryLengthSurvives` | `testIncompressibleInputOfEveryTagBoundaryLengthSurvives` |
| `tests/test_persistence_compression.py` | 69 | `test_aSingleRepeatedByteSurvives` | `testASingleRepeatedByteSurvives` |
| `tests/test_persistence_compression.py` | 80 | `test_aRepeatingPatternLongerThanOneCopyTagSurvives` | `testARepeatingPatternLongerThanOneCopyTagSurvives` |
| `tests/test_persistence_compression.py` | 86 | `test_matchesReachingBackPastTheShortCopyWindowSurvive` | `testMatchesReachingBackPastTheShortCopyWindowSurvive` |
| `tests/test_persistence_compression.py` | 94 | `test_everyFrameOfEveryDocumentReEncodesToItself` | `testEveryFrameOfEveryDocumentReEncodesToItself` |
| `tests/test_persistence_compression.py` | 106 | `test_theEncoderKeepsEmittingBackReferences` | `testTheEncoderKeepsEmittingBackReferences` |
| `tests/test_persistence_decimal128.py` | 58 | `test_theFormatLimitsMatchTheStandardLibrary` | `testTheFormatLimitsMatchTheStandardLibrary` |
| `tests/test_persistence_decimal128.py` | 73 | `test_aValueDecodesExactlyRatherThanApproximately` | `testAValueDecodesExactlyRatherThanApproximately` |
| `tests/test_persistence_decimal128.py` | 86 | `test_theSignIsTheTopBitRatherThanAField` | `testTheSignIsTheTopBitRatherThanAField` |
| `tests/test_persistence_decimal128.py` | 93 | `test_theLargeCoefficientLayoutReadsAsZero` | `testTheLargeCoefficientLayoutReadsAsZero` |
| `tests/test_persistence_decimal128.py` | 106 | `test_aShortBufferIsRefused` | `testAShortBufferIsRejected` |
| `tests/test_persistence_decimal128.py` | 112 | `test_decodingIgnoresTheCallersDecimalContext` | `testDecodingIgnoresTheCallersDecimalContext` |
| `tests/test_persistence_decimal128.py` | 129 | `test_allThirtyFourDigitsSurviveADecode` | `testAllThirtyFourDigitsSurviveADecode` |
| `tests/test_persistence_decimal128.py` | 153 | `test_aValueRoundTripsThroughItsBytes` | `testAValueRoundTripsThroughItsBytes` |
| `tests/test_persistence_decimal128.py` | 161 | `test_theEncodedFormIsSixteenBytes` | `testTheEncodedFormIsSixteenBytes` |
| `tests/test_persistence_decimal128.py` | 165 | `test_everyDocumentValueReEncodesToWhatNumbersWrote` | `testEveryDocumentValueReEncodesToWhatNumbersWrote` |
| `tests/test_persistence_decimal128.py` | 198 | `test_whatCannotBeRepresentedIsRefused` | `testWhatCannotBeRepresentedIsRejected` |
| `tests/test_persistence_decimal128.py` | 204 | `test_theRefusalHappensWhenTheValueIsMadeNotWhenItIsWritten` | `testTheRejectionHappensWhenTheValueIsMadeNotWhenItIsWritten` |
| `tests/test_persistence_iwa.py` | 61 | `test_everyArchiveStreamReSerializesByteIdentically` | `testEveryArchiveStreamReSerializesByteIdentically` |
| `tests/test_persistence_iwa.py` | 73 | `test_framingSurvivesTheCompressor` | `testFramingSurvivesTheCompressor` |
| `tests/test_persistence_iwa.py` | 82 | `test_framingChunksAtSixtyFourKilobytes` | `testFramingChunksAtSixtyFourKilobytes` |
| `tests/test_persistence_iwa.py` | 92 | `test_anEmptyPayloadStillProducesOneFrame` | `testAnEmptyPayloadStillProducesOneFrame` |
| `tests/test_persistence_iwa.py` | 100 | `test_anUnmodifiedMemberReplaysItsOriginalBytes` | `testAnUnmodifiedMemberReplaysItsOriginalBytes` |
| `tests/test_persistence_iwa.py` | 107 | `test_aModifiedMemberIsRebuiltRatherThanReplayed` | `testAModifiedMemberIsRebuiltRatherThanReplayed` |
| `tests/test_persistence_iwa.py` | 126 | `test_anEditedBodyIsWhatComesBackOut` | `testAnEditedBodyIsWhatReadsBack` |
| `tests/test_persistence_iwa.py` | 138 | `test_aResizedBodyUpdatesTheDeclaredLength` | `testAResizedBodyUpdatesTheDeclaredLength` |
| `tests/test_persistence_iwa.py` | 152 | `test_unmodeledArchiveInfoFieldsSurviveARewrite` | `testUnmodeledArchiveInfoFieldsSurviveARewrite` |
| `tests/test_persistence_iwa.py` | 197 | `test_replacingAMessageOfAnUnknownArchiveIsRefused` | `testReplacingAMessageOfAnUnknownArchiveIsRejected` |
| `tests/test_persistence_iwa.py` | 203 | `test_replacingAMessageIndexOutOfRangeIsRefused` | `testReplacingAMessageIndexOutOfRangeIsRejected` |
| `tests/test_persistence_iwa.py` | 209 | `test_aMemberWithNeitherBytesNorEditsIsRefused` | `testAMemberWithNeitherBytesNorEditsIsRejected` |
| `tests/test_persistence_iwa.py` | 215 | `test_anArchiveWithNoStoredInfoIsRefused` | `testAnArchiveWithNoStoredInfoIsRejected` |
| `tests/test_persistence_varint.py` | 21 | `test_aVarintRoundTripsThroughBothHalves` | `testAVarintRoundTripsThroughBothHalves` |
| `tests/test_persistence_varint.py` | 29 | `test_theEncodingIsSevenBitsPerByteWithAContinuationFlag` | `testTheEncodingIsSevenBitsPerByteWithAContinuationFlag` |
| `tests/test_persistence_varint.py` | 38 | `test_aVarintIsReadFromAnOffsetAndReportsWhereItEnded` | `testAVarintIsReadFromAnOffsetAndReportsWhereItEnded` |
| `tests/test_persistence_varint.py` | 46 | `test_aNegativeValueIsRefusedRatherThanWrapped` | `testANegativeValueIsRejectedRatherThanWrapped` |
| `tests/test_persistence_varint.py` | 52 | `test_aVarintRunningPastTheBufferIsRefused` | `testAVarintRunningPastTheBufferIsRejected` |
| `tests/test_persistence_varint.py` | 58 | `test_anOverlongVarintIsRefused` | `testAnOverlongVarintIsRejected` |
| `tests/test_persistence_varint.py` | 64 | `test_theErrorNamesVarintsRatherThanSnappy` | `testTheErrorNamesVarintsRatherThanSnappy` |
| `tests/test_stroke.py` | 94 | `test_every_solid_dashed_or_empty_stroke_composes_back_to_its_bytes` | `testEverySolidDashedOrEmptyStrokeComposesBackToItsBytes` |
| `tests/test_stroke.py` | 112 | `test_a_border_chosen_by_style_alone_takes_the_gridline_stroke` | `testABorderChosenByStyleAloneTakesTheGridlineStroke` |
| `tests/test_stroke.py` | 119 | `test_a_cell_border_dash_is_in_multiples_of_its_width` | `testACellBorderDashIsInMultiplesOfItsWidth` |
| `tests/test_stroke.py` | 129 | `test_a_dotted_cell_border_has_a_round_cap_and_join` | `testADottedCellBorderHasARoundCapAndJoin` |
| `tests/test_stroke.py` | 136 | `test_a_border_color_keeps_its_alpha` | `testABorderColorKeepsItsAlpha` |
| `tests/test_stroke.py` | 142 | `test_a_brush_reads_by_its_name_before_its_solid_pattern` | `testABrushReadsByItsNameBeforeItsSolidPattern` |
| `tests/test_stroke.py` | 155 | `test_a_brush_is_carried_and_never_composed` | `testABrushIsCarriedAndNeverComposed` |
| `tests/test_stroke.py` | 174 | `test_a_stroke_numbers_cannot_store_is_refused` | `testAStrokeNumbersCannotStoreIsRejected` |
| `tests/test_stroke.py` | 192 | `test_a_dash_numbers_cannot_store_is_refused` | `testADashNumbersCannotStoreIsRejected` |
| `tests/test_table_style.py` | 51 | `test_each_gridline_button_hides_its_one_line` | `testEachGridlineButtonHidesItsOneLine` |
| `tests/test_table_style.py` | 60 | `test_an_outline_style_reads_as_the_outline_stroke` | `testAnOutlineStyleReadsAsTheOutlineStroke` |
| `tests/test_table_style.py` | 66 | `test_outline_none_hides_the_outline_and_keeps_its_stroke` | `testOutlineNoneHidesTheOutlineAndKeepsItsStroke` |
| `tests/test_table_style.py` | 72 | `test_outline_table_title_reads_from_the_table` | `testOutlineTableTitleReadsFromTheTable` |
| `tests/test_table_style.py` | 83 | `test_a_line_set_writes_the_variation_numbers_wrote` | `testALineSetWritesTheVariationNumbersWrote` |
| `tests/test_table_style.py` | 98 | `test_setting_what_a_table_draws_changes_and_writes_nothing` | `testSettingWhatATableDrawsChangesAndWritesNothing` |
| `tests/test_table_style.py` | 109 | `test_a_style_equal_to_the_root_names_the_root` | `testAStyleEqualToTheRootNamesTheRoot` |
| `tests/test_table_style.py` | 117 | `test_a_created_table_starts_from_the_reset_and_keeps_what_is_set` | `testACreatedTableStartsFromTheResetAndKeepsWhatIsSet` |
| `tests/test_table_style.py` | 135 | `test_a_line_pybers_cannot_hold_is_refused` | `testALinePybersCannotHoldIsRejected` |
| `tests/test_table_style.py` | 144 | `test_the_text_form_reads_back_what_it_prints` | `testTheTextFormReadsBackWhatItPrints` |
| `tests/test_table_style.py` | 150 | `test_a_longhand_changes_one_part_of_a_line` | `testALonghandChangesOnePartOfALine` |
| `tests/test_table_style.py` | 172 | `test_text_a_table_style_lacks_is_refused` | `testTextATableStyleLacksIsRejected` |
| `tests/test_table_style.py` | 194 | `test_an_edge_with_no_border_shows_the_table_line_for_its_section` | `testAnEdgeWithNoBorderShowsTheTableLineForItsSection` |
| `tests/test_table_style.py` | 210 | `test_a_hidden_table_line_shows_nothing_at_its_section` | `testAHiddenTableLineShowsNothingAtItsSection` |
| `tests/test_table_style.py` | 217 | `test_of_two_facing_strokes_the_later_shows` | `testOfTwoFacingStrokesTheLaterShows` |
| `tests/test_table_style.py` | 223 | `test_a_hidden_border_shows_nothing_over_the_gridline` | `testAHiddenBorderShowsNothingOverTheGridline` |
| `tests/test_table_style.py` | 230 | `test_a_line_inside_a_merge_shows_nothing` | `testALineInsideAMergeShowsNothing` |
| `tests/test_table_style.py` | 251 | `test_an_edge_between_two_lines_of_a_band_shows_that_bands_line` | `testAnEdgeBetweenTwoLinesOfABandShowsThatBandsLine` |
| `tests/test_table_style.py` | 262 | `test_a_line_no_control_hides_takes_a_stroke_but_not_none` | `testALineNoControlHidesTakesAStrokeButNotNone` |
| `tests/test_table_style.py` | 269 | `test_a_document_whose_theme_has_no_table_preset_still_opens` | `testADocumentWhoseThemeHasNoTablePresetStillOpens` |
| `tests/test_writer.py` | 168 | `test_thereAreDocumentsToWriteAtAll` | `testThereAreDocumentsToWriteAtAll` |
| `tests/test_writer.py` | 174 | `test_everyDocumentWritesBackWithEveryArchiveUnchanged` | `testEveryDocumentWritesBackWithEveryArchiveUnchanged` |
| `tests/test_writer.py` | 195 | `test_aSavedDocumentReadsBackAsTheSameDocument` | `testASavedDocumentReadsBackAsTheSameDocument` |
| `tests/test_writer.py` | 208 | `test_savingWithNoPathWritesBackWhereTheDocumentCameFrom` | `testSavingWithNoPathWritesBackToTheDocumentsPath` |
| `tests/test_writer.py` | 221 | `test_savingIsRepeatableAndLeavesTheDocumentUsable` | `testSavingIsRepeatableAndLeavesTheDocumentUsable` |
| `tests/test_writer.py` | 236 | `test_savingADocumentBuiltInMemoryWithNoPathIsRefused` | `testSavingADocumentBuiltInMemoryWithNoPathIsRejected` |
| `tests/test_writer.py` | 242 | `test_savingInPlaceWithNoSourcePathIsRefused` | `testSavingInPlaceWithNoSourcePathIsRejected` |
| `tests/test_writer.py` | 251 | `test_savingIntoAMissingDirectoryIsRefused` | `testSavingIntoAMissingDirectoryIsRejected` |
| `tests/test_writer.py` | 259 | `test_aFailedSaveLeavesTheExistingFileIntact` | `testAFailedSaveLeavesTheExistingFileIntact` |
| `tests/test_writer.py` | 292 | `test_writeDocumentIsTheSameCallAsSave` | `testWriteDocumentIsTheSameCallAsSave` |
| `tests/test_writer.py` | 306 | `test_aDecimalWrittenToACellIsThereWhenTheFileIsReopened` | `testADecimalWrittenToACellIsThereWhenTheFileIsReopened` |
| `tests/test_writer.py` | 327 | `test_noDigitsAreGainedOrLostAcrossTheRoundTrip` | `testNoDigitsAreGainedOrLostAcrossTheRoundTrip` |
| `tests/test_writer.py` | 344 | `test_oneEditChangesOnlyItsTileAndTheDirtySet` | `testOneEditChangesOnlyItsTileAndTheDirtySet` |
| `tests/test_writer.py` | 374 | `test_aSaveThatChangesNothingWritesNoDirtySet` | `testASaveThatChangesNothingWritesNoDirtySet` |
| `tests/test_writer.py` | 389 | `test_theNeighborsOfAnEditedCellAreUntouched` | `testTheNeighborsOfAnEditedCellAreUntouched` |
| `tests/test_writer.py` | 408 | `test_aCellsNumberFormatSurvivesAnEdit` | `testACellsNumberFormatSurvivesAnEdit` |
| `tests/test_writer.py` | 440 | `test_writingOverAFormulaIsRefused` | `testWritingOverAFormulaIsRejected` |
| `tests/test_writer.py` | 456 | `test_textWrittenOverANumberIsSavedAndReadsBack` | `testTextWrittenOverANumberIsSavedAndReadsBack` |
| `tests/test_writer.py` | 471 | `test_writingSomethingNeitherTextNorANumberIsStillRefused` | `testWritingSomethingNeitherTextNorANumberIsStillRejected` |
| `tests/test_writer.py` | 494 | `test_theGoldenFileHoldsWhatItClaimsTo` | `testTheGoldenFileHoldsItsClaims` |
| `tests/test_writer.py` | 512 | `test_theMultiSheetGoldenHoldsWhatItClaimsTo` | `testTheMultiSheetGoldenHoldsItsClaims` |
| `tests/test_writer.py` | 542 | `test_theGoldenAsksNumbersToRecalculateTheCellsThatMoved` | `testTheGoldenAsksNumbersToRecalculateTheCellsThatMoved` |
| `tests/test_writer.py` | 587 | `test_everyTableResolvesToACalculationEngineOwnerId` | `testEveryTableResolvesToACalculationEngineOwnerId` |
| `tests/test_writer.py` | 667 | `test_aMergeSurvivesASaveAndAReopen` | `testAMergeSurvivesASaveAndAReopen` |
| `tests/test_writer.py` | 682 | `test_aMergeRemovesTheRecordOfEveryCellItSwallows` | `testAMergeRemovesTheRecordOfEveryCellItSwallows` |
| `tests/test_writer.py` | 701 | `test_unmergingEmptiesTheStoreAndKeepsIt` | `testUnmergingEmptiesTheStoreAndKeepsIt` |
| `tests/test_writer.py` | 733 | `test_aMergeWrittenHereMatchesTheOneNumbersWrote` | `testAMergeWrittenHereMatchesTheOneNumbersWrote` |
| `tests/test_writer.py` | 751 | `test_savingATableWhoseMergesDidNotChangeRewritesNothing` | `testSavingATableWhoseMergesDidNotChangeRewritesNothing` |
| `tests/test_writer.py` | 761 | `test_theMergeGoldensHoldWhatTheyClaimTo` | `testTheMergeGoldensHoldTheirClaims` |
| `tests/test_writer.py` | 793 | `test_editingAndSavingRepeatedlyKeepsWorking` | `testEditingAndSavingRepeatedlyKeepsWorking` |
| `tests/test_writer.py` | 881 | `test_aFormulaWrittenIntoAnUnstoredRowSurvivesTheSave` | `testAFormulaWrittenIntoAnUnstoredRowSurvivesTheSave` |
| `tests/test_writer.py` | 901 | `test_aRowThisSaveCreatedCountsItsOwnCellsAndKeepsRowOrder` | `testARowThisSaveCreatedCountsItsOwnCellsAndKeepsRowOrder` |
| `tests/test_writer.py` | 923 | `test_aFormulaAlreadyInAStoredRowStillWritesUnchanged` | `testAFormulaAlreadyInAStoredRowStillWritesUnchanged` |
| `tests/test_writer.py` | 937 | `test_theCreatedRowGoldenHoldsWhatItClaimsTo` | `testTheCreatedRowGoldenHoldsItsClaims` |
| `tests/test_writer.py` | 1014 | `test_theSameTextInTwoCellsIsPooledOnceWithACount` | `testTheSameTextInTwoCellsIsPooledOnceWithACount` |
| `tests/test_writer.py` | 1029 | `test_changingOneCellSharingAnEntryLeavesTheOtherAlone` | `testChangingOneCellSharingAnEntryLeavesTheOtherAlone` |
| `tests/test_writer.py` | 1047 | `test_aTypeChangeMovesTheFormatIntoTheSlotItsKindUses` | `testATypeChangeMovesTheFormatIntoTheSlotItsKindUses` |
| `tests/test_writer.py` | 1070 | `test_aTypeChangeDropsTheControlTheOldValueWoreTypeChange` | `testATypeChangeDropsTheControlTheOldValueWoreTypeChange` |
| `tests/test_writer.py` | 1089 | `test_aRecordShapedFromASiblingDoesNotInheritItsControl` | `testARecordShapedFromASiblingDoesNotInheritItsControl` |
| `tests/test_writer.py` | 1105 | `test_theFirstTextInATableOfNumbersIsWritten` | `testTheFirstTextInATableOfNumbersIsWritten` |
| `tests/test_writer.py` | 1125 | `test_writingIntoAnEmptyCellLeavesTheCellItsShapeCameFrom` | `testWritingIntoAnEmptyCellLeavesItsShapeSourceUnchanged` |
| `tests/test_writer.py` | 1146 | `test_aCreatedFormatEntryReachesTheFile` | `testACreatedFormatEntryReachesTheFile` |
| `tests/test_writer.py` | 1164 | `test_aPlainNumericEditLeavesTheFormatListAlone` | `testAPlainNumericEditLeavesTheFormatListAlone` |
