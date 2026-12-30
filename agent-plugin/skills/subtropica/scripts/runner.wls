(* runner.wls <request.json> <jobDir> <sha256 of the request>

   The only file of the SubTropica agent plugin that loads SubTropica.  The supervisor of a
   job starts it (st_agent/supervise.py).  The request was validated by the Python core:
   every expression in it is a syntax tree, and this file builds Wolfram expressions from
   the trees with Plus, Times, Power and a fixed table of symbols.  No text of a request is
   given to ToExpression.  The runner does not trust the request file: it compares its hash
   with the one that the core computed, and checks the type of every field it uses.

   Operations ("op" of the request): "integrate", "evaluate", "doctor",
   "library_expression".

   Files written into jobDir: result.json (always; "ok" -> true on success), and for an
   integration result.m (the value, InputForm), letters.m (the table of square-root
   letters) and channels.m (the coefficients whose positivity makes a point Euclidean;
   written only if the analysis of the integrand worked).

   Every variable of this file has the prefix "sr": the package exports short names (args,
   opts, vars, one-letter symbols), and a variable with such a name would become the
   package's symbol at the load. *)

srArgs = Rest[$ScriptCommandLine];
If[Length[srArgs] =!= 3, Print["usage: runner.wls <request.json> <jobDir> <sha256>"]; Exit[2]];
srRequestFile = srArgs[[1]]; srJobDir = srArgs[[2]]; srDigest = srArgs[[3]];
srT0 = AbsoluteTime[];

srClean[srS_String] := StringTake[StringReplace[srS, RegularExpression["[^\\x20-\\x7E]"] -> " "], UpTo[600]];
srWrite[srAssoc_Association] := Export[FileNameJoin[{srJobDir, "result.json"}], srAssoc, "RawJSON"];
srFail[srReason_String, srMore_Association : <||>] := (
   srWrite[Join[<|"ok" -> False, "kind" -> "failed", "reason" -> srClean[srReason]|>, srMore]];
   Print["runner: ", srClean[srReason]]; Exit[1]);

If[! StringQ[srDigest] || ToLowerCase[Quiet[FileHash[srRequestFile, "SHA256", All, "HexString"]]] =!= ToLowerCase[srDigest],
  srFail["the request file is not the one that the core wrote"]];
srRequest = Quiet[Import[srRequestFile, "RawJSON"]];
If[! AssociationQ[srRequest], srFail["the request file is not a JSON object"]];
srOp = Lookup[srRequest, "op", ""];
If[! MemberQ[{"integrate", "evaluate", "doctor", "library_expression"}, srOp], srFail["unknown operation"]];
SetDirectory[srJobDir];

(* ------------------------------------------------------------------ the package *)

srRoot = Environment["SUBTROPICA_ROOT"];
If[! StringQ[srRoot] || ! FileExistsQ[FileNameJoin[{srRoot, "SubTropica.wl"}]],
  srFail["SubTropica was not found: SUBTROPICA_ROOT does not name a directory with SubTropica.wl"]];

srPrinted = {};
Internal`AddHandler["Message", (If[MatchQ[#, Hold[_, True]], AppendTo[srPrinted, #]] &)];
srMessages[] := (srClean[ToString[#[[1]]] <> " (" <> ToString[#[[2]]] <> ")"]) & /@
   Tally[Cases[srPrinted, HoldPattern[MessageName[srSy_, srTg_]] :> ToString[Unevaluated[srSy]] <> "::" <> srTg, Infinity]];

(* the banner of the load is not printed; what the package prints during a run goes to run.log *)
Block[{Print = Null &},
  If[FileExistsQ[FileNameJoin[{srRoot, "HyperIntica.wl"}]], Get[FileNameJoin[{srRoot, "HyperIntica.wl"}]]];
  Get[FileNameJoin[{srRoot, "SubTropica.wl"}]]];
srVersion = If[Names["SubTropica`$SubTropicaVersion"] === {}, "", ToString[Symbol["SubTropica`$SubTropicaVersion"]]];
srVersionParts = If[StringMatchQ[srVersion, RegularExpression["[0-9]{1,4}(\\.[0-9]{1,6}){0,4}"]], FromDigits /@ StringSplit[srVersion, "."], {}];
srSupported = srVersionParts =!= {} &&
   (First[srVersionParts] >= 2 || (Length[srVersionParts] >= 3 && srVersionParts[[1 ;; 2]] === {1, 2} && srVersionParts[[3]] >= 17));
If[! srSupported,
  srFail["SubTropica " <> srVersion <> " is not supported: the plugin needs 2.0 or later, or 1.2.17 and later of the 1.2 line",
   <|"version" -> srVersion, "root" -> srRoot|>]];

(* a symbol of the package by name, whether it is exported or private; None if absent *)
srPackageSymbol[srName_String] := Module[{srFound},
   srFound = Join[Names["SubTropica`" <> srName], Names["SubTropica`Private`" <> srName], Names["HyperIntica`" <> srName]];
   If[srFound === {}, None, First[srFound]]];
(* the name comes from Names, never from a request *)
srSetPackage[srName_String, srValue_] := With[{srFull = srPackageSymbol[srName]},
   If[StringQ[srFull], ToExpression[srFull, InputForm, Function[srS, srS = srValue, HoldFirst]]; True, False]];
srSetPackage["$STSuppressStaleWarn", True];

(* a checkout uses its own HyperFLINT binary; the user's configuration file is not written *)
srArch = Switch[{$OperatingSystem, $ProcessorType},
   {"MacOSX", "ARM64"}, "macos-arm64", {"MacOSX", _}, "macos-x86_64", {"Unix", _}, "linux-x86_64", _, "other"];
srHF = FileNameJoin[{srRoot, "HyperFLINT", "dist", srArch, "hyperflint"}];
srHFData = FileNameJoin[{srRoot, "HyperFLINT", "data", "mzv_reductions.json"}];
srHFPointer = FileExistsQ[srHF] && FileByteCount[srHF] < 1000;   (* a Git LFS pointer, not a binary *)
If[FileExistsQ[srHF] && ! srHFPointer,
  srSetPackage["$STHyperFlintPath", srHF];
  If[FileExistsQ[srHFData], srSetPackage["$STHyperFlintDataPath", srHFData]]];

srVersions[] := Module[{srInfo},
   srInfo = If[Names["SubTropica`STVersionInfo"] =!= {}, Quiet[Symbol["SubTropica`STVersionInfo"][]], <||>];
   If[AssociationQ[srInfo], (srClean[ToString[#, InputForm]] &) /@ KeyTake[srInfo,
      {"SubTropicaVersion", "LoadedLibraryVersion", "LibraryVersionMatch", "AllowCLI", "CLIVersion", "HyperFlintPath"}], <||>]];

(* ------------------------------------------------------------------ doctor *)

If[srOp === "doctor",
  Module[{srDeps, srLib},
   srDeps = Quiet[Check[Symbol["SubTropica`STCheckDependencies"][], <||>]];
   srLib = FileNameJoin[{srRoot, "library-bundled"}];
   srWrite[<|"ok" -> True, "kind" -> "doctor", "version" -> srVersion, "root" -> srRoot,
      "wolfram" -> $Version, "user_directory" -> srClean[$UserBaseDirectory], "architecture" -> srArch, "versions" -> srVersions[],
      "hyperflint_binary" -> Which[srHFPointer, "a Git LFS pointer stands in place of the binary: run git lfs pull in the checkout",
         FileExistsQ[srHF], srHF, True, "none in the package directory (the HyperFLINT paclet, or HyperIntica, is used)"],
      "integrator" -> srClean[ToString["Integrator" /. Options[Symbol["SubTropica`STIntegrate"]] /. "Integrator" -> "?"]],
      "dependencies" -> If[AssociationQ[srDeps],
        (If[AssociationQ[#], srClean[ToString[Lookup[#, "status", "?"]] <> If[TrueQ[Lookup[#, "required", False]], " (required)", ""] <>
             If[StringQ[Lookup[#, "version", ""]] && Lookup[#, "version", ""] =!= "", ", " <> StringTake[Lookup[#, "version", ""], UpTo[60]], ""]],
            srClean[StringTake[ToString[#, InputForm], UpTo[80]]]] &) /@ srDeps,
        srClean[StringTake[ToString[srDeps, InputForm], UpTo[300]]]],
      "library_entries" -> If[DirectoryQ[srLib], Length[FileNames["entry.json", srLib, 3]], 0],
      "processors" -> $ProcessorCount, "messages" -> srMessages[], "seconds" -> Round[AbsoluteTime[] - srT0, 0.1]|>]];
  Exit[0]];

(* ------------------------------------------------------------------ symbols and trees *)

srEps := Symbol["SubTropica`eps"];
srReserved = {"eps", "m", "M", "mm", "MM", "l", "p", "q"};
srNamePattern = RegularExpression["eps|mm|MM|s[1-9]{2,8}|x[0-9]{1,3}|prm[0-9]{1,4}"];

(* The symbol for a name of the request.  Only four kinds of names exist in a validated
   request: the regulator, a kinematic symbol (mm, MM, s12, ...), an integration variable
   (x1, ...), a generated parameter (prm1, ...).  A symbol must be inert: no values of its
   own, and not a Global twin of a name that has a meaning in the package. *)
srSymbol[srName_String] := Module[{srSym},
   If[! StringMatchQ[srName, srNamePattern],
     srFail["the request contains a name outside the grammar: " <> StringTake[srName, UpTo[40]]]];
   srSym = Symbol[srName];
   If[! MatchQ[srSym, _Symbol] || ! MemberQ[{"SubTropica`", "Global`"}, Context[Evaluate[srSym]]] ||
      (MemberQ[srReserved, srName] && Context[Evaluate[srSym]] =!= "SubTropica`"),
     srFail["the name " <> srName <> " does not resolve to an inert symbol of the package"]];
   srSym];
srSymbol[srOther_] := srFail["the request contains a name that is not a string"];
srIndexed[srName_String, srIndex_Integer] := (
   If[! MemberQ[{"m", "M", "mm", "MM"}, srName] || srIndex < 1 || srIndex > 99,
     srFail["the request contains an indexed name outside the grammar: " <> StringTake[srName, UpTo[40]]]];
   Symbol["SubTropica`" <> srName][srIndex]);
srIndexed[srOther___] := srFail["the request contains a malformed indexed name"];

srBuild[{"int", srS_String}] := If[StringMatchQ[srS, RegularExpression["-?[0-9]{1,80}"]],
   If[StringStartsQ[srS, "-"], -FromDigits[StringDrop[srS, 1]], FromDigits[srS]],
   srFail["the request contains a malformed integer"]];
srBuild[{"sym", srN_String}] := srSymbol[srN];
srBuild[{"idx", srN_String, srI_Integer}] := srIndexed[srN, srI];
srBuild[{"add", srL_List}] := Plus @@ (srBuild /@ srL);
srBuild[{"mul", srL_List}] := Times @@ (srBuild /@ srL);
srBuild[{"pow", srB_, srE_}] := Power[srBuild[srB], srBuild[srE]];
srBuild[srOther_] := srFail["the request contains a malformed expression tree"];
srChecked[srExpr_] := (If[! FreeQ[srExpr, ComplexInfinity | Indeterminate | _Overflow | _DirectedInfinity],
    srFail["an expression of the request is infinite or undefined"]]; srExpr);

srVertex[srV_Integer] /; 1 <= srV <= 99 := srV;
srVertex[srOther_] := srFail["the request contains a vertex that is not an integer from 1 to 99"];
srMass[{"zero"}] := 0;
srMass[{srN : ("m" | "M")}] := Symbol["SubTropica`" <> srN];
srMass[{srN : ("m" | "M"), srI_Integer}] := srIndexed[srN, srI];
srMass[srOther_] := srFail["the request contains a malformed mass label"];

(* text for the agent: the generated names replaced by the names of the user *)
srNames = With[{srN = Lookup[srRequest, "names", <||>]},
   If[AssociationQ[srN] && AllTrue[Keys[srN], StringMatchQ[#, RegularExpression["prm[0-9]{1,4}"]] &] &&
      AllTrue[Values[srN], StringQ[#] && StringMatchQ[#, RegularExpression["[A-Za-z][A-Za-z0-9]{0,31}"]] &], srN, <||>]];
srText[srExpr_, srLimit_ : 4000] := StringTake[
   StringReplace[ToString[srExpr, InputForm], (WordBoundary ~~ # ~~ WordBoundary -> srNames[#]) & /@ Keys[srNames]], UpTo[srLimit]];

(* ------------------------------------------------------------------ expressions read back *)

(* An expression that comes from a file (a result of a job, the letters, a stored library
   result) is checked before anything of it is evaluated.
   1. As text it may contain only the characters of a result in InputForm.  This excludes
      strings, backslashes (and with them box syntax, which the parser would interpret),
      and the operators ; ! & # @ = : < | ? _ ' " %.
   2. It is parsed held.
   3. Every symbol in it must be a System symbol of results (arithmetic, logarithms,
      constants), a symbol of the package that occurs in results, or an inert symbol: one
      of the contexts Global, SubTropica, HyperIntica without any definition. *)
srTextPattern = RegularExpression["[A-Za-z0-9`$ \\t\\r\\n{}\\[\\](),.*^+/>-]*"];
srSystemAllowed = {"SeriesData", "List", "Plus", "Times", "Power", "Rational", "Complex", "Log", "Pi", "E", "I", "EulerGamma",
   "Sqrt", "Rule", "Zeta", "PolyLog", "PolyGamma", "Gamma", "Catalan", "HoldComplete"};
srPackageAllowed = {"Hlog", "Mpl", "mzv", "zeta", "delta", "Wm", "Wp", "ZeroInfPeriod", "eps", "m", "M", "mm", "MM"};
srSymbolOK = Function[srS,
   With[{srN = SymbolName[Unevaluated[srS]], srC = Context[srS]},
    Which[
     srC === "System`", MemberQ[srSystemAllowed, srN],
     MemberQ[{"SubTropica`", "HyperIntica`"}, srC] && MemberQ[srPackageAllowed, srN], True,
     MemberQ[{"Global`", "SubTropica`", "HyperIntica`"}, srC],
     OwnValues[srS] === {} && DownValues[srS] === {} && UpValues[srS] === {} && SubValues[srS] === {} && NValues[srS] === {},
     True, False]], HoldAllComplete];
srAtomOK = Function[srA, ! AtomQ[Unevaluated[srA]] || MatchQ[Unevaluated[srA], _Integer | _Rational | _Real | _Complex | _Symbol], HoldAllComplete];
srCheckHeld[srHeld_HoldComplete] := Module[{srBadAtoms, srSyms, srBad},
   srBadAtoms = Cases[srHeld, _?(Function[srA, ! srAtomOK[srA], HoldAllComplete]), {1, Infinity}, Heads -> True];
   If[srBadAtoms =!= {}, srFail["a stored expression contains something other than numbers and symbols"]];
   srSyms = DeleteDuplicates[Cases[srHeld, srS_Symbol :> HoldComplete[srS], {1, Infinity}, Heads -> True]];
   srBad = Select[srSyms, ! (srSymbolOK @@ #) &];
   If[srBad =!= {},
     srFail["a stored expression contains a symbol that does not occur in results: " <>
        StringTake[StringRiffle[(Function[srS, SymbolName[Unevaluated[srS]], HoldAllComplete] @@ #) & /@ srBad, ", "], UpTo[200]]]];
   srHeld];
srCheckHeld[srOther_] := srFail["a stored expression does not parse"];
srParseHeld[srTextIn_String] := (
   If[StringLength[srTextIn] > 5*10^7 || ! StringMatchQ[srTextIn, srTextPattern],
     srFail["a stored expression contains characters that do not occur in results"]];
   (* One expression only.  Line ends become spaces, so that text with several expressions
      on separate lines is one product under HoldComplete, which srCheckHeld then examines
      as a whole; nothing here depends on how ToExpression treats several expressions.  A
      file that Put wrote breaks its lines between tokens, where a space means the same. *)
   srCheckHeld[Quiet[Check[ToExpression[StringReplace[srTextIn, {"\r" -> " ", "\n" -> " "}], InputForm, HoldComplete], $Failed]]]);
srParseHeld[srOther_] := srFail["a stored expression is not text"];
srReadFile[srFile_String] := Module[{srTextIn = Quiet[ReadString[srFile]]},
   If[! StringQ[srTextIn], srFail["a file of the job cannot be read"]];
   ReleaseHold[srParseHeld[srTextIn]]];

(* ------------------------------------------------------------------ library expression *)

If[srOp === "library_expression",
  Module[{srFile, srRecords, srId, srRecord, srHeld, srValue},
   (* the file is addressed by topology and configuration directory names, which the core
      took from its index of the package's own library *)
   If[! StringQ[Lookup[srRequest, "topology", 0]] || ! StringQ[Lookup[srRequest, "configuration", 0]] ||
      ! StringMatchQ[srRequest["topology"], RegularExpression["[0-9A-Za-z_]{1,120}"]] ||
      ! StringMatchQ[srRequest["configuration"], RegularExpression["[0-9A-Za-z_]{1,120}"]],
     srFail["malformed library address"]];
   srFile = FileNameJoin[{srRoot, "library-bundled", srRequest["topology"], srRequest["configuration"], "results.json"}];
   srRecords = Quiet[Import[srFile, "RawJSON"]];
   If[! AssociationQ[srRecords] || ! AssociationQ[Lookup[srRecords, "Results", None]], srFail["the entry has no stored result"]];
   srId = Lookup[srRequest, "record", First[Keys[srRecords["Results"]]]];
   srRecord = If[StringQ[srId], Lookup[srRecords["Results"], srId, <||>], <||>];
   If[! AssociationQ[srRecord], srFail["the entry has no such record"]];
   (* the stored text comes from a submission: it is opened held and checked before release *)
   srHeld = Which[
     StringQ[Lookup[srRecord, "resultCompressed", None]],
     srCheckHeld[Quiet[Check[Uncompress[srRecord["resultCompressed"], HoldComplete], $Failed]]],
     StringQ[Lookup[srRecord, "resultInputForm", None]],
     srParseHeld[srRecord["resultInputForm"]],
     True, srFail["the record has no stored expression"]];
   srValue = ReleaseHold[srHeld];
   Put[srValue, FileNameJoin[{srJobDir, "result.m"}]];
   srWrite[<|"ok" -> True, "kind" -> "library_expression", "record" -> srClean[srId], "leaves" -> LeafCount[srValue],
      "stored_as" -> If[StringQ[Lookup[srRecord, "resultCompressed", None]], "resultCompressed", "resultInputForm"],
      "version" -> srVersion, "seconds" -> Round[AbsoluteTime[] - srT0, 0.1]|>]];
  Exit[0]];

(* ------------------------------------------------------------------ evaluate *)

(* the free symbols of an expression: everything that needs a value at a point *)
srResultHeads = {"eps", "delta", "Wm", "Wp", "mzv", "zeta", "Hlog", "Mpl", "ZeroInfPeriod"};
srFreeSymbols[srExpr_] := Module[{srMarked, srIdx, srHeadOf = <|"mm" -> mm, "MM" -> MM, "m" -> m, "M" -> M|>},
   (* an indexed mass such as MM[1] is one symbol: its head is kept as a string in the
      marker, so that the search for plain symbols below does not find it *)
   srMarked = srExpr /. (srH : (mm | MM | m | M))[srI_Integer] :> srIdx[SymbolName[srH], srI];
   Join[
    DeleteDuplicates[Cases[srMarked, srIdx[srH_String, srI_] :> srHeadOf[srH][srI], {0, Infinity}]],
    DeleteDuplicates[Cases[srMarked, srS_Symbol /; Context[srS] =!= "System`" && srS =!= srIdx && ! MemberQ[srResultHeads, SymbolName[srS]], {0, Infinity}]]]];

If[srOp === "evaluate",
  Module[{srSource, srValue, srLetters, srChannels, srHasChannels, srPoint, srMissing, srBadChannels, srDeltas, srSigns, srVals, srCoeffs, srRows},
   srSource = Lookup[srRequest, "source_dir", ""];
   If[! StringQ[srSource] || ! FileExistsQ[FileNameJoin[{srSource, "result.m"}]], srFail["the job has no result to evaluate"]];
   srValue = srReadFile[FileNameJoin[{srSource, "result.m"}]];
   If[Head[srValue] =!= SeriesData, srFail["the result of the job is not a series"]];
   srLetters = If[FileExistsQ[FileNameJoin[{srSource, "letters.m"}]], srReadFile[FileNameJoin[{srSource, "letters.m"}]], {}];
   If[! MatchQ[srLetters, {((Wm | Wp)[_Integer] -> _) ...}], srFail["the letters of the job are malformed"]];
   srHasChannels = FileExistsQ[FileNameJoin[{srSource, "channels.m"}]];
   srChannels = If[srHasChannels, srReadFile[FileNameJoin[{srSource, "channels.m"}]], {}];
   If[! ListQ[srChannels], srFail["the Euclidean test of the job is malformed"]];
   If[! ListQ[Lookup[srRequest, "point", {}]], srFail["a point is a list of pairs"]];
   srPoint = (If[! MatchQ[#, {_, _}], srFail["a point is a list of pairs"]]; srChecked[srBuild[#[[1]]]] -> srChecked[srBuild[#[[2]]]]) & /@ Lookup[srRequest, "point", {}];
   If[! AllTrue[srPoint, MatchQ[#, (_Symbol | (mm | MM)[_Integer]) -> (_Integer | _Rational)] &],
     srFail["a point gives one rational number to each symbol"]];
   srValue = srValue /. srLetters;
   srMissing = Complement[srFreeSymbols[{Normal[srValue], srChannels}], First /@ srPoint];
   If[srMissing =!= {}, srFail["the point gives no value to " <> srText[srMissing, 400], <|"missing" -> (srText[#, 60] &) /@ srMissing|>]];
   (* without the coefficients of the Euclidean test, a result with free symbols is not evaluated *)
   If[! srHasChannels && srFreeSymbols[Normal[srValue]] =!= {},
     srFail["no Euclidean test is available for this job, so the plugin does not evaluate its result at a point", <|"not_euclidean" -> True|>]];
   srBadChannels = Select[srChannels /. srPoint, ! (NumericQ[#] && TrueQ[# > 0]) &];
   If[srBadChannels =!= {},
     srFail["the point is not shown to be Euclidean: " <> ToString[Length[srBadChannels]] <> " of " <> ToString[Length[srChannels]] <>
        " coefficients of the integrand's polynomials are not positive there", <|"not_euclidean" -> True|>]];
   srDeltas = Union[Cases[srValue, _delta, {0, Infinity}]];
   If[Length[srDeltas] > 8, srFail["the result has more than 8 contour symbols"]];
   srSigns = If[srDeltas === {}, {{}}, (Thread[srDeltas -> #] &) /@ Tuples[{1, -1}, Length[srDeltas]]];
   srVals = (STToGinsh[Normal[srValue] /. # /. srPoint] &) /@ srSigns;
   If[! FreeQ[srVals, $Failed], srFail["the numerical evaluation failed (ginsh)", <|"messages" -> srMessages[]|>]];
   srCoeffs[srV_] := Table[srK -> SeriesCoefficient[Series[srV, {srEps, 0, srValue[[5]] - 1}], srK], {srK, srValue[[4]], srValue[[5]] - 1}];
   srRows = Function[srV, srCoeffs[srV]] /@ srVals;
   If[! AllTrue[Flatten[srRows][[All, 2]], NumericQ],
     srFail["the series does not evaluate to numbers at this point", <|"messages" -> srMessages[]|>]];
   srRows = Map[<|"eps_power" -> #[[1]], "re" -> ToString[N[Re[#[[2]]], 16], CForm], "im" -> ToString[N[Im[#[[2]]], 16], CForm]|> &, srRows, {2}];
   srWrite[<|"ok" -> True, "kind" -> "evaluate", "coefficients" -> First[srRows],
      "contour_symbols" -> Length[srDeltas],
      "other_signs" -> If[Length[srRows] > 1, Rest[srRows], {}],
      "note" -> If[Length[srRows] > 1, "the result contains contour symbols delta[...]: coefficients holds the value for all signs +1, other_signs the remaining sign choices; a physical value must not depend on them at a Euclidean point", ""],
      "messages" -> srMessages[], "seconds" -> Round[AbsoluteTime[] - srT0, 0.1]|>]];
  Exit[0]];

(* ------------------------------------------------------------------ integrate *)

srForm = Lookup[srRequest, "form", ""];
(* the kernel number: at most the setting that the supervisor passed, whatever the request file says *)
srKernelLimit = With[{srEnv = Environment["SUBTROPICA_MAX_KERNELS"]},
   If[StringQ[srEnv] && StringMatchQ[srEnv, RegularExpression["[0-9]{1,3}"]], Clip[FromDigits[srEnv], {1, 64}], 4]];
srKernels = With[{srAsked = Lookup[srRequest, "kernels", 4]}, If[IntegerQ[srAsked], Clip[srAsked, {1, srKernelLimit}], srKernelLimit]];
srOptionsIn = Lookup[srRequest, "options", <||>];
If[! AssociationQ[srOptionsIn], srFail["the options of the request are malformed"]];
srHas[srKey_String] := MemberQ[First /@ Options[STIntegrate], srKey];

srInput = Switch[srForm,
   "graph" | "cni",
   If[! MatchQ[Lookup[srRequest, "edges", 0], {{_, _, _} ..}] || ! MatchQ[Lookup[srRequest, "nodes", 0], {{_, _} ...}],
     srFail["the graph of the request is malformed"]];
   {({{srVertex[#[[1]]], srVertex[#[[2]]]}, srMass[#[[3]]]} &) /@ srRequest["edges"], ({srVertex[#[[1]]], srMass[#[[2]]]} &) /@ srRequest["nodes"]},
   "euler", Null,
   _, srFail["unknown form"]];
If[srForm === "euler",
  If[! MatchQ[Lookup[srRequest, "variables", 0], {__String}] ||
     ! AllTrue[srRequest["variables"], StringMatchQ[#, RegularExpression["x[0-9]{1,3}"]] &] || ! DuplicateFreeQ[srRequest["variables"]],
    srFail["the variables of the request are malformed"]];
  srIntegrand = srChecked[srBuild[srRequest["integrand"]]];
  srVariables = srSymbol /@ srRequest["variables"]];

(* each option with a check of its type and value *)
srOptions = {};
srOpt[srKey_String, srTest_, srMap_ : Identity] := If[KeyExistsQ[srOptionsIn, srKey],
   If[TrueQ[srTest[srOptionsIn[srKey]]], If[srHas[srKey], AppendTo[srOptions, srKey -> srMap[srOptionsIn[srKey]]]],
    srFail["the option " <> srKey <> " of the request has a value outside its range"]]];
srOpt["Order", IntegerQ[#] && -12 <= # <= 8 &];
If[KeyExistsQ[srOptionsIn, "Dimension"],
  With[{srDim = srChecked[srBuild[srOptionsIn["Dimension"]]]},
   If[FreeQ[srDim, srEps] || ! PolynomialQ[srDim, srEps] || Exponent[srDim, srEps] =!= 1 || Complement[Cases[srDim, _Symbol, {0, Infinity}], {srEps}] =!= {},
     srFail["the option Dimension of the request has a value outside its range"]];
   AppendTo[srOptions, "Dimension" -> srDim]]];
If[! ListQ[Lookup[srOptionsIn, "Substitutions", {}]], srFail["the substitutions of the request are malformed"]];
srSubstitutions = (If[! MatchQ[#, {_, _}], srFail["the substitutions of the request are malformed"]];
     srChecked[srBuild[#[[1]]]] -> srChecked[srBuild[#[[2]]]]) & /@ Lookup[srOptionsIn, "Substitutions", {}];
If[! AllTrue[srSubstitutions, MatchQ[First[#], _Symbol | (mm | MM)[_Integer]] && FreeQ[Last[#], srEps] &],
  srFail["a substitution of the request does not have a kinematic symbol on its left side"]];
(* the package applies substitutions repeatedly: a right side must not contain a substituted symbol *)
If[AnyTrue[srSubstitutions, ! FreeQ[Last[#], Alternatives @@ (First /@ srSubstitutions)] &],
  srFail["a substitution of the request has a substituted symbol on its right side"]];
If[srSubstitutions =!= {}, AppendTo[srOptions, "Substitutions" -> srSubstitutions]];
srOpt["Subtraction", MemberQ[{"Automatic", "Damped", "Undamped"}, #] &, (# /. "Automatic" -> Automatic) &];
srOpt["Integrator", MemberQ[{"Automatic", "HyperFLINT", "HyperIntica"}, #] &, (# /. "Automatic" -> Automatic) &];
srOpt["FindRoots", MemberQ[{True, False, "Automatic"}, #] &, (# /. "Automatic" -> Automatic) &];
srOpt["TimeBudget", IntegerQ[#] && 1 <= # <= 604800 &];
srOpt["MemoryBudget", IntegerQ[#] && 256 <= # <= 1048576 &];
srShown = srOptions;   (* the options that the agent chose, for the text of the call *)
srOptions = Join[srOptions, {"KernelsAvailable" -> srKernels, "CleanOutput" -> TrueQ[Lookup[srRequest, "clean_output", False]],
    "SetProblemID" -> "job" <> StringTake[FileNameTake[srJobDir], UpTo[8]]}];
srOptions = Select[srOptions, srHas[First[#]] &];

(* the load of the machine follows the kernel number: HyperFLINT's threads, polymake's share *)
srSetPackage["$STHyperFlintThreads", ToString[srKernels]];
srSetPackage["$PolymakeConcurrencyFraction", Min[1, srKernels/$ProcessorCount]];
(* the tracking directory of this job, apart from the user's own sessions *)
srTracking = FileNameJoin[{srJobDir, "tracking"}];
If[srPackageSymbol["$STJobTrackingDir"] =!= None,
  Quiet[CreateDirectory[srTracking]];
  srSetPackage["$STJobTrackingDir", srTracking];
  srSetPackage["$STCompletedJobsLog", FileNameJoin[{srTracking, "completed_jobs.log"}]]];
(* the stage reports of the package (a private interface; the plugin calls them approximate) *)
If[srPackageSymbol["$stUIComms"] =!= None && srHas["UIComms"],
  srSetPackage["$stUIComms", <|"IPCDir" -> srJobDir|>];
  AppendTo[srOptions, "UIComms" -> <|"IPCDir" -> srJobDir|>]];

(* The representation that the package integrates, and the Euclidean test.  A point is
   Euclidean if every polynomial of the integrand that is not raised to a positive integer
   power has positive coefficients there (in the integration variables), and every factor
   without integration variables that is raised to a power other than an integer is
   positive.  The test is sufficient, not necessary.  It is available only if the
   integrand is a product of powers; otherwise no channels.m is written. *)
srTuple = If[srForm === "euler",
   {1, srIntegrand, srVariables, Complement[Cases[srIntegrand, _Symbol, {0, Infinity}], srVariables, {srEps}]},
   Quiet[Check[STGenerateIntegrand[srInput, Sequence @@ FilterRules[srOptions, Options[STGenerateIntegrand]]], $Failed]]];
srTupleQ = MatchQ[srTuple, {_, _, {__Symbol}, _List}];
srChannels = None;
If[srTupleQ,
  Module[{srFactors, srPairs, srAnyX, srList = {}, srGood = True},
   srAnyX[srE_] := ! FreeQ[srE, Alternatives @@ srTuple[[3]]];
   srFactors = Flatten[(If[Head[#] === Times, List @@ #, {#}] &) /@ {srTuple[[1]], srTuple[[2]]}];
   srPairs = Replace[srFactors, {Power[srB_, srE_] :> {srB, srE}, srB_ :> {srB, 1}}, {1}];
   Do[
    With[{srB = srPair[[1]], srE = srPair[[2]]},
     Which[
      srAnyX[srE], srGood = False,                                            (* a variable in an exponent: not a product of powers *)
      srAnyX[srB] && ! PolynomialQ[srB, srTuple[[3]]], srGood = False,           (* not a polynomial in the variables, whatever its exponent: a sum can hide a pole *)
      srAnyX[srB] && IntegerQ[srE] && srE > 0, Null,                            (* a positive integer power of a polynomial needs no condition *)
      srAnyX[srB], srList = Join[srList, Last /@ CoefficientRules[srB, srTuple[[3]]]],
      srAnyX[srB], srGood = False,                                            (* not a polynomial in the variables *)
      IntegerQ[srE] || NumericQ[srB] && TrueQ[srB > 0], Null,                   (* a factor without variables to an integer power, or a positive number *)
      FreeQ[srB, _Symbol?(Context[#] =!= "System`" && # =!= srEps &)], Null,   (* a function of eps alone, such as Gamma[1 + eps] *)
      True, AppendTo[srList, srB]]],
    {srPair, srPairs}];
   If[srGood, srChannels = DeleteDuplicates[Select[srList, ! (NumericQ[#] && TrueQ[# > 0]) &]]]]];
(* a substitution must name a kinematic symbol that the package itself produces *)
If[srForm =!= "euler" && srSubstitutions =!= {},
  Module[{srPlain, srUnknown},
   srPlain = Quiet[Check[STGenerateIntegrand[srInput, Sequence @@ FilterRules[DeleteCases[srOptions, "Substitutions" -> _], Options[STGenerateIntegrand]]], $Failed]];
   If[MatchQ[srPlain, {_, _, _List, _List}],
    srUnknown = Complement[First /@ srSubstitutions, srPlain[[4]]];
    If[srUnknown =!= {},
     srFail["the substitutions name " <> srText[srUnknown, 300] <> ", which the package does not produce for this graph; its kinematic symbols are " <> srText[srPlain[[4]], 600]]]]]];

(* the call *)
srShownText = If[srShown === {}, "", ", " <> StringTake[srText[srShown, 100000], {2, -2}]];
srCallText = StringTake[If[srForm === "euler",
    "STIntegrate[" <> srText[srIntegrand, 3000] <> ", " <> StringRiffle[ToString /@ srVariables, ", "] <> srShownText <> "]",
    "STIntegrate[" <> srText[srInput, 3000] <> srShownText <> "]"], UpTo[6000]];
{srSeconds, srValue} = AbsoluteTiming[CheckAbort[
    If[srForm === "euler", STIntegrate[srIntegrand, Sequence @@ srVariables, Sequence @@ srOptions], STIntegrate[srInput, Sequence @@ srOptions]],
    $Aborted]];

srKind = Which[Head[srValue] === SeriesData, "series", srValue === $Aborted, "aborted", True, "failed"];
srRoute = If[Names["SubTropica`$STLastRoute"] =!= {} && AssociationQ[Symbol["SubTropica`$STLastRoute"]], Symbol["SubTropica`$STLastRoute"], <||>];
Put[srValue, FileNameJoin[{srJobDir, "result.m"}]];
srLetterRules = If[Names["HyperIntica`GetAlgebraicBackSubRules"] =!= {}, Quiet[Check[Symbol["HyperIntica`GetAlgebraicBackSubRules"][], {}]], {}];
srLetterRules = If[MatchQ[srLetterRules, {(_Rule | _RuleDelayed) ...}], Rule @@@ srLetterRules, {}];
Put[srLetterRules, FileNameJoin[{srJobDir, "letters.m"}]];
If[ListQ[srChannels], Put[srChannels, FileNameJoin[{srJobDir, "channels.m"}]]];

(* what each symbol of the result means *)
srMeaning[srS_] := Module[{srN = ToString[srS, InputForm]},
   Which[
    KeyExistsQ[srNames, srN], "the parameter " <> srNames[srN] <> " of the request",
    StringMatchQ[srN, "mm" ~~ ___], "the square of the internal mass " <> StringReplace[srN, "mm" -> "m", 1],
    StringMatchQ[srN, "MM" ~~ ___], "the square of the external mass " <> StringReplace[srN, "MM" -> "M", 1] <> " (the squared momentum of that leg)",
    StringMatchQ[srN, RegularExpression["s[1-9]+"]], "the Mandelstam invariant (" <> StringRiffle[("p" <> # &) /@ Characters[StringDrop[srN, 1]], " + "] <> ")^2, where p_i is the momentum of the i-th node of the request",
    True, "a symbol of the request"]];
srFree = If[srKind === "series", srFreeSymbols[{Normal[srValue], If[ListQ[srChannels], srChannels, {}]}], {}];

srWrite[<|
   "ok" -> (srKind === "series"), "kind" -> srKind,
   "reason" -> Switch[srKind, "series", "", "aborted", "the integration was aborted", _, "STIntegrate did not return a series; see messages and the log"],
   "source" -> If[Lookup[srRoute, "Route", ""] === "Stored", "stored", "integrated"],
   "call" -> srCallText,
   "form" -> srForm, "cni" -> srClean[ToString[Lookup[srRequest, "cni", ""]]],
   "dimension" -> srText["Dimension" /. srOptions /. "Dimension" -> ("Dimension" /. Options[STIntegrate])],
   "order" -> ("Order" /. srOptions /. "Order" -> 0),
   "normalization" -> If[srForm === "euler",
      "the value is the integral of the integrand over 0 < x_i < Infinity with the measure dx1 ... dxn",
      "Normalization -> " <> ToString["Normalization" /. Options[STIntegrate] /. "Normalization" -> "default", InputForm] <>
       ": the value is the prefactor times the integral of the integrand over positive x_i with the measure dx1/x1 ... dxn/xn, " <>
       "where one variable is set to 1 (the integrand is homogeneous of degree 0). The fields prefactor and integrand " <>
       "give both factors for this integral, in Feynman parameters"],
   "prefactor" -> If[srTupleQ, srText[srTuple[[1]], 2000], ""],
   "integrand" -> If[srTupleQ, srText[srTuple[[2]], 6000], ""],
   "variables" -> If[srTupleQ, ToString /@ srTuple[[3]], {}],
   "symbols" -> Association[(srText[#, 60] -> srMeaning[#]) & /@ srFree],
   "names" -> srNames,
   "series_from" -> If[srKind === "series", srValue[[4]], Null], "series_through" -> If[srKind === "series", srValue[[5]] - 1, Null],
   "leaves" -> LeafCount[srValue],
   "contour_symbols" -> If[srKind === "series", Length[Union[Cases[srValue, _delta, {0, Infinity}]]], 0],
   "square_root_letters" -> Length[srLetterRules],
   "euclidean_test" -> If[ListQ[srChannels], "available (" <> ToString[Length[srChannels]] <> " coefficients must be positive)",
      "not available: the integrand is not a product of powers of polynomials, so evaluate refuses points for this job"],
   "clean_output" -> TrueQ[Lookup[srRequest, "clean_output", False]],
   "integrator" -> srClean[ToString["Integrator" /. srOptions /. "Integrator" -> ("Integrator" /. Options[STIntegrate])]],
   "route" -> srClean[ToString[KeyTake[srRoute, {"Route", "Class", "FastPath", "Status", "Gauge", "Order", "Tier", "Rung", "Certificate", "Terms", "Fallback"}], InputForm]],
   "kernels" -> srKernels, "version" -> srVersion, "versions" -> srVersions[], "wolfram" -> $Version,
   "messages" -> srMessages[], "integrate_seconds" -> Round[srSeconds, 0.1], "seconds" -> Round[AbsoluteTime[] - srT0, 0.1]|>];
Exit[If[srKind === "series", 0, 1]];
