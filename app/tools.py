"""Outils d'analyse Pandas : tous les calculs se font ici, pas dans le LLM."""
import csv
import importlib
import io
import json
import logging
import numbers
import warnings
from pathlib import Path
import pandas as pd
from . import config
from .schema import (
    AggregateArgs,
    DescribeDatasetArgs,
    HistogramArgs,
    QueryRowsArgs,
    ValueCountsArgs,
)

SUPPORTED_EXTENSIONS = {
    ".csv", ".tsv", ".txt", ".xlsx", ".xls", ".json", ".jsonl", ".ndjson", ".parquet",
}
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "—", "?", "missing", "nil"}
NUMERIC_OPS = {"sum", "mean", "median", "min", "max", "std"}
MAX_GROUPES = 50


class ToolError(ValueError):
    """Argument ou opération interdite pour un outil."""


class LoadError(ValueError):
    """Fichier illisible ou format non pris en charge."""


# --------------------------------------------------------------------------- #
# Chargement
# --------------------------------------------------------------------------- #

def _decode(raw: bytes) -> str:
    for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise LoadError("Encodage non reconnu")


def _sniff_delimiter(text: str) -> str:
    lines = [line for line in text.splitlines()[:20] if line.strip()]
    sample = "\n".join(lines)
    try:
        return csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
    except csv.Error:
        counts = {d: [line.count(d) for line in lines[:10]] for d in ",;\t|"}
        scored = {d: (max(c) if c else 0, len(set(c))) for d, c in counts.items()}
        best = max(scored, key=lambda d: (scored[d][1] == 1, scored[d][0]))
        return best if scored[best][0] > 0 else ","


def _read_flat_text(raw: bytes, force_delimiter: str | None = None) -> pd.DataFrame:
    text = _decode(raw)
    delimiter = force_delimiter or _sniff_delimiter(text)
    df = pd.read_csv(
        io.StringIO(text), sep=delimiter, engine="python", on_bad_lines="skip",
        dtype=str, keep_default_na=False, na_filter=False,
    )
    return df


def _read_excel(raw: bytes) -> pd.DataFrame:
    return pd.read_excel(io.BytesIO(raw), sheet_name=0)


def _json_records(payload) -> pd.DataFrame:
    if isinstance(payload, dict):
        lists = [v for v in payload.values() if isinstance(v, list)]
        if len(lists) == 1:
            payload = lists[0]
        else:
            payload = [payload]
    if not isinstance(payload, list):
        raise LoadError("JSON sans tableau d'enregistrements")
    return pd.json_normalize(payload)


def _read_json(raw: bytes) -> pd.DataFrame:
    return _json_records(json.loads(_decode(raw)))


def _read_jsonl(raw: bytes) -> pd.DataFrame:
    records = [json.loads(line) for line in _decode(raw).splitlines() if line.strip()]
    return _json_records(records)


def _read_parquet(raw: bytes) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(raw))


def _normalize_frame(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df = df.dropna(axis=1, how="all").dropna(axis=0, how="all")
    names, seen = [], {}
    for col in df.columns:
        name = str(col).strip() or "colonne"
        if name in seen:
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 0
        names.append(name)
    df.columns = names
    return df.reset_index(drop=True)


def _looks_like_identifier_name(name: str) -> bool:
    low = name.strip().lower()
    tokens = low.replace("-", "_").replace(" ", "_").split("_")
    if any(token in {"id", "code", "postal", "zip", "phone", "tel", "ref", "reference", "sku", "num", "numero", "number"} for token in tokens):
        return True
    return low.endswith("_id") or low.endswith("_code") or "postal" in low


def _has_leading_zero(values: pd.Series) -> bool:
    text = values.dropna().astype(str).str.strip()
    return bool(text.str.match(r"^0\d+$").any()) and text.nunique() > 1


def _numeric_candidate(s: pd.Series) -> pd.Series | None:
    txt = s.astype("string").str.strip()
    txt = txt.mask(txt.str.lower().isin(MISSING_TOKENS))
    percent = txt.str.endswith("%", na=False)
    cleaned = txt.str.replace(r"[\s\u00a0€$£¥%]", "", regex=True)
    has_dot = cleaned.str.contains(r"\.", na=False).any()
    cleaned = cleaned.str.replace(",", "" if has_dot else ".", regex=False)
    parsed = pd.to_numeric(cleaned, errors="coerce")
    non_missing = txt.notna().sum()
    if non_missing and parsed.notna().sum() / non_missing >= 0.9:
        parsed = parsed.where(~percent, parsed / 100)
        return parsed
    return None


def _datetime_candidate(s: pd.Series) -> pd.Series | None:
    txt = s.astype("string").str.strip()
    if not txt.str.contains(r"[-/:]|[A-Za-z]", na=False).any():
        return None
    try:
        parsed = pd.to_datetime(txt, errors="coerce", format="mixed")
    except Exception:
        return None
    non_missing = txt.notna().sum()
    if non_missing and parsed.notna().sum() / non_missing >= 0.9:
        return parsed
    return None


def _normalize_values(df: pd.DataFrame) -> pd.DataFrame:
    for name in df.columns:
        s = df[name]
        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            if _looks_like_identifier_name(str(name)):
                df[name] = s.astype("string").astype(object)
            continue
        if s.dtype == object or pd.api.types.is_string_dtype(s):
            text = s.astype("string").str.strip()
            text = text.mask(text.str.lower().isin(MISSING_TOKENS))
            text = text.astype(object).where(text.notna(), None)
            if _looks_like_identifier_name(str(name)) or _has_leading_zero(text):
                df[name] = text
                continue
            numeric = _numeric_candidate(text)
            if numeric is not None:
                df[name] = numeric
                continue
            temporal = _datetime_candidate(text)
            if temporal is not None:
                df[name] = temporal
                continue
            df[name] = text
    return df


def read_table(raw: bytes, filename: str | None = None) -> pd.DataFrame:
    """Charge un fichier CSV/TSV/Excel/JSON/JSONL/Parquet en DataFrame normalisé."""
    ext = Path(filename or "").suffix.lower()
    if ext and ext not in SUPPORTED_EXTENSIONS:
        raise LoadError(f"Format non pris en charge : {ext}")
    try:
        if ext in {".xlsx", ".xls"}:
            df = _read_excel(raw)
        elif ext == ".json":
            df = _read_json(raw)
        elif ext in {".jsonl", ".ndjson"}:
            df = _read_jsonl(raw)
        elif ext == ".parquet":
            df = _read_parquet(raw)
        elif ext == ".tsv":
            df = _read_flat_text(raw, "\t")
        else:
            df = _read_flat_text(raw)
    except LoadError:
        raise
    except Exception as exc:
        raise LoadError(f"Fichier illisible : {exc}") from exc
    if df.empty or len(df.columns) == 0:
        raise LoadError("Le fichier ne contient aucune ligne exploitable")
    df = _normalize_frame(df)
    df = _normalize_values(df)
    return df


def to_parquet(df: pd.DataFrame) -> bytes:
    buffer = io.BytesIO()
    df.to_parquet(buffer, index=False)
    return buffer.getvalue()


def from_parquet(blob: bytes) -> pd.DataFrame:
    return pd.read_parquet(io.BytesIO(blob))


# --------------------------------------------------------------------------- #
# Profil
# --------------------------------------------------------------------------- #

def infer_role(s: pd.Series) -> str:
    values = s.dropna()
    if values.empty:
        return "vide"
    if pd.api.types.is_bool_dtype(s):
        return "categorie"
    if pd.api.types.is_datetime64_any_dtype(s):
        return "date"
    if pd.api.types.is_numeric_dtype(s):
        if _looks_like_identifier_name(str(s.name)):
            return "identifiant"
        return "mesure"
    n = len(values)
    unique = values.nunique()
    if pd.api.types.is_object_dtype(s):
        if _looks_like_identifier_name(str(s.name)) or _has_leading_zero(s):
            return "identifiant"
        short = values.astype(str).str.len().mean() <= 30
        if n > 20 and unique / n > 0.9 and short:
            return "identifiant"
        if values.astype(str).str.len().mean() > 40:
            return "texte"
    if unique <= 50 and unique <= max(20, n * 0.5):
        return "categorie"
    return "texte"


def _clean(value):
    if value is None:
        return None
    if isinstance(value, (list, tuple, dict, set)):
        return str(value)
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(value, bool):
        return bool(value)
    if isinstance(value, (pd.Timestamp, pd.Period)):
        return str(value)
    if isinstance(value, numbers.Real):
        rounded = round(float(value), 4)
        return int(rounded) if rounded.is_integer() else rounded
    return str(value)


def _basic_column_info(s: pd.Series, role: str) -> dict:
    missing = int(s.isna().sum())
    info = {
        "role": role,
        "type": str(s.dtype),
        "manquants": missing,
        "manquants_pct": round(missing / len(s) * 100, 1) if len(s) else 0.0,
        "uniques": int(s.nunique()),
    }
    if role == "mesure":
        info.update({k: _clean(getattr(s, k)()) for k in ("min", "max", "mean", "median")})
        info["q1"] = _clean(s.quantile(0.25))
        info["q3"] = _clean(s.quantile(0.75))
    elif role == "date":
        info["min"] = _clean(s.min())
        info["max"] = _clean(s.max())
    elif role == "categorie":
        info["top"] = {str(k): int(v) for k, v in s.value_counts().head(5).items()}
    elif role == "identifiant":
        info["exemples"] = [_clean(v) for v in s.dropna().head(3)]
    return info


def profile_data_basic(df: pd.DataFrame) -> dict:
    columns = {}
    for name in df.columns:
        s = df[name]
        columns[str(name)] = _basic_column_info(s, infer_role(s))
    return {"lignes": len(df), "doublons": int(df.duplicated().sum()), "colonnes": columns}


PROFILE_SAMPLE_ROWS = 50_000


def _profile_report_class():
    for module_name in ("data_profiling", "ydata_profiling", "pandas_profiling"):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                module = importlib.import_module(module_name)
            return module.ProfileReport
        except Exception:
            continue
    return None


def _sanitize(value):
    if isinstance(value, dict):
        return {str(k): _sanitize(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_sanitize(v) for v in value]
    if isinstance(value, (bool, str)) or value is None:
        return value
    if isinstance(value, numbers.Integral):
        return int(value)
    if isinstance(value, numbers.Real):
        number = float(value)
        return number if number == number and abs(number) != float("inf") else None
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def _ydata_column_info(s: pd.Series, var: dict) -> dict:
    role = infer_role(s)
    info = _basic_column_info(s, role)
    n_missing = var.get("n_missing")
    if isinstance(n_missing, numbers.Integral):
        info["manquants"] = int(n_missing)
    p_missing = var.get("p_missing")
    if isinstance(p_missing, numbers.Real):
        info["manquants_pct"] = round(float(p_missing) * 100, 1)
    n_distinct = var.get("n_distinct")
    if isinstance(n_distinct, numbers.Integral):
        info["uniques"] = int(n_distinct)

    def pick(key):
        value = var.get(key)
        return _sanitize(value) if value is not None else None

    if role == "mesure":
        stats = {
            "min": pick("min"),
            "max": pick("max"),
            "mean": pick("mean"),
            "median": pick("50%"),
            "q1": pick("25%"),
            "q3": pick("75%"),
        }
        info.update({k: v for k, v in stats.items() if v is not None})
    elif role == "date":
        for key in ("min", "max"):
            value = pick(key)
            if value is not None:
                info[key] = value
    elif role == "categorie":
        counts = var.get("value_counts_without_nan")
        if isinstance(counts, dict) and counts:
            info["top"] = {str(k): int(v) for k, v in list(counts.items())[:5]}
    elif role == "identifiant":
        rows = var.get("first_rows")
        if isinstance(rows, dict) and rows:
            info["exemples"] = [_sanitize(v) for v in list(rows.values())[:3]]
    return info


def profile_data_ydata(df: pd.DataFrame) -> dict:
    report_class = _profile_report_class()
    if report_class is None:
        raise RuntimeError("Module de profilage indisponible")
    sampled = len(df) > PROFILE_SAMPLE_ROWS
    frame = df.sample(PROFILE_SAMPLE_ROWS, random_state=0) if sampled else df
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        report = report_class(frame, minimal=True, progress_bar=False)
        payload = json.loads(report.to_json())
    payload = _sanitize(payload)
    variables = payload.get("variables") or {}
    columns = {}
    for name in df.columns:
        s = df[name]
        var = variables.get(str(name)) or {}
        columns[str(name)] = _ydata_column_info(s, var)
    profile = {
        "lignes": len(df),
        "doublons": int(df.duplicated().sum()),
        "colonnes": columns,
        "alertes": payload.get("alerts") or [],
        "moteur": "ydata-profiling",
    }
    types = (payload.get("table") or {}).get("types")
    if isinstance(types, dict):
        profile["types"] = {str(k): int(v) for k, v in types.items()}
    if sampled:
        profile["echantillonne"] = True
    return profile


def profile_data(df: pd.DataFrame) -> dict:
    if not config.USE_YDATA_PROFILE:
        return profile_data_basic(df)
    try:
        return profile_data_ydata(df)
    except Exception:
        logging.getLogger(__name__).warning(
            "Profilage ydata-profiling indisponible, repli sur le profil basique", exc_info=True
        )
        return profile_data_basic(df)


def schema_summary(profile: dict, max_columns: int = 60, max_chars: int = 2500) -> str:
    """Résumé compact du profil pour le prompt (au lieu du JSON complet)."""
    columns = list(profile.get("colonnes", {}).items())
    lines = [
        f"{profile.get('lignes', 0)} lignes, {profile.get('doublons', 0)} doublons, "
        f"{len(columns)} colonnes."
    ]
    alerts = profile.get("alertes") or []
    if alerts:
        lines.append("Alertes qualité : " + " ; ".join(str(a) for a in alerts[:10]))
    for name, info in columns[:max_columns]:
        parts = [info.get("role", "?"), f"manquants {info.get('manquants_pct', 0)}%"]
        if "top" in info:
            parts.append("top: " + ", ".join(f"{k}({v})" for k, v in list(info["top"].items())[:3]))
        elif "mean" in info:
            parts.append(f"min {info.get('min')} / méd {info.get('median')} / moy {info.get('mean')} / max {info.get('max')}")
        elif "exemples" in info:
            parts.append("ex: " + ", ".join(str(v) for v in info["exemples"]))
        elif "min" in info:
            parts.append(f"{info.get('min')} → {info.get('max')}")
        lines.append(f"- {name} [{'; '.join(parts)}]")
    if len(columns) > max_columns:
        lines.append(f"... et {len(columns) - max_columns} autres colonnes")
    text = "\n".join(lines)
    return text[:max_chars]


# --------------------------------------------------------------------------- #
# Outils
# --------------------------------------------------------------------------- #

def _series(df: pd.DataFrame, name: str) -> pd.Series:
    if name not in df.columns:
        raise ToolError(f"Colonne inconnue : {name}")
    return df[name]


def _bucket(dt: pd.Series, bucket: str) -> pd.Series:
    if bucket == "hour":
        return dt.dt.floor("h")
    if bucket == "day":
        return dt.dt.floor("D")
    if bucket == "week":
        return dt.dt.to_period("W").dt.start_time
    if bucket == "month":
        return dt.dt.to_period("M").dt.start_time
    if bucket == "quarter":
        return dt.dt.to_period("Q").dt.start_time
    return dt.dt.to_period("Y").dt.start_time


def _date_series(df: pd.DataFrame, name: str) -> pd.Series:
    s = _series(df, name)
    if pd.api.types.is_datetime64_any_dtype(s):
        return s
    if pd.api.types.is_numeric_dtype(s):
        values = s.dropna()
        if not values.empty:
            median = float(values.median())
            if 1e9 <= abs(median) < 1e11:
                return pd.to_datetime(s, unit="s", errors="coerce")
            if 1e11 < abs(median) < 1e14:
                return pd.to_datetime(s, unit="ms", errors="coerce")
        raise ToolError(f"Colonne de date attendue : {name}")
    parsed = pd.to_datetime(s, errors="coerce", format="mixed")
    if parsed.notna().sum() == 0:
        raise ToolError(f"Colonne de date attendue : {name}")
    return parsed


def _key(k) -> str:
    if isinstance(k, pd.Timestamp):
        return k.strftime("%Y-%m-%d") if (k.hour, k.minute, k.second) == (0, 0, 0) else k.strftime("%Y-%m-%d %H:%M")
    return str(k)


def _compare_mask(s: pd.Series, op: str, value) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(s):
        target = pd.to_datetime(value, errors="coerce")
        if pd.isna(target):
            raise ToolError("Valeur de date attendue")
        domain = s
    elif pd.api.types.is_numeric_dtype(s):
        target = pd.to_numeric(pd.Series([value]), errors="coerce").iloc[0]
        if pd.isna(target):
            raise ToolError("Valeur numérique attendue")
        domain = s
    else:
        domain = s.astype(str)
        target = str(value)
    if op == "eq":
        return domain == target
    if op == "ne":
        return domain != target
    if op == "gt":
        return domain > target
    if op == "gte":
        return domain >= target
    if op == "lt":
        return domain < target
    return domain <= target


def query_rows(df: pd.DataFrame, args: QueryRowsArgs) -> dict:
    s = _series(df, args.column)
    op = args.operator
    if op == "isna":
        mask = s.isna()
    elif op == "notna":
        mask = s.notna()
    elif op == "in":
        if args.value is None:
            raise ToolError("Valeur requise pour cet opérateur")
        items = args.value if isinstance(args.value, (list, tuple)) else str(args.value).split(",")
        items = [str(i).strip() for i in items]
        if pd.api.types.is_datetime64_any_dtype(s):
            parsed = pd.to_datetime(items, errors="coerce")
            mask = s.isin(parsed)
        elif pd.api.types.is_numeric_dtype(s):
            parsed = pd.to_numeric(pd.Series(items), errors="coerce").dropna()
            mask = s.isin(parsed)
        else:
            lowered = {i.lower() for i in items}
            mask = s.astype(str).str.lower().isin(lowered)
    else:
        if args.value is None:
            raise ToolError("Valeur requise pour cet opérateur")
        if op == "contains":
            mask = s.astype(str).str.contains(str(args.value), case=False, na=False, regex=False)
        elif op == "matches":
            try:
                mask = s.astype(str).str.contains(str(args.value), case=False, na=False, regex=True)
            except Exception as exc:
                raise ToolError(f"Expression régulière invalide : {exc}") from exc
        else:
            mask = _compare_mask(s, op, args.value)
    total = int(mask.sum())
    rows = df.loc[mask].head(args.limit)
    columns = [str(c) for c in df.columns]
    records = [{str(col): _clean(row[col]) for col in columns} for _, row in rows.iterrows()]
    return {"colonnes": columns, "total_correspondances": total, "lignes": records}


def _values(df: pd.DataFrame, column: str, op: str) -> pd.Series:
    s = _series(df, column)
    if op in NUMERIC_OPS:
        if not pd.api.types.is_numeric_dtype(s):
            s = pd.to_numeric(s, errors="coerce")
        if s.notna().sum() == 0:
            raise ToolError("Aucune valeur numérique dans cette colonne")
    return s


def aggregate(df: pd.DataFrame, args: AggregateArgs) -> dict:
    if args.bucket is not None:
        if args.group_by is None:
            if args.op not in ("count", "nunique"):
                raise ToolError(
                    "Pour agréger une colonne par période, indiquez la colonne de dates dans group_by "
                    "(ex. column='montant', op='mean', group_by='date', bucket='month')"
                )
            dt = _date_series(df, args.column)
            keys = _bucket(dt, args.bucket)
            values = _series(df, args.column)
            source = args.column
        else:
            dt = _date_series(df, args.group_by)
            keys = _bucket(dt, args.bucket)
            values = _values(df, args.column, args.op)
            source = args.group_by
        valid = keys.notna() & values.notna()
        grouped = values[valid].groupby(keys[valid]).agg(args.op)
        grouped = grouped.sort_index().head(MAX_GROUPES)
        return {
            "colonne": args.column,
            "operation": args.op,
            "group_by": source,
            "bucket": args.bucket,
            "groupes": [{"groupe": _key(k), "valeur": _clean(v)} for k, v in grouped.items()],
        }
    if args.group_by is not None:
        values = _values(df, args.column, args.op)
        groups = _series(df, args.group_by)
        valid = groups.notna() & values.notna()
        grouped = values[valid].groupby(groups[valid].astype(str)).agg(args.op).head(MAX_GROUPES)
        return {
            "colonne": args.column,
            "operation": args.op,
            "group_by": args.group_by,
            "groupes": [{"groupe": str(k), "valeur": _clean(v)} for k, v in grouped.items()],
        }
    values = _values(df, args.column, args.op)
    return {"colonne": args.column, "operation": args.op, "valeur": _clean(values.agg(args.op))}


def _auto_bucket(dt: pd.Series) -> str:
    span = dt.max() - dt.min()
    days = span.total_seconds() / 86400 if hasattr(span, "total_seconds") else 0
    if days <= 2:
        return "hour"
    if days <= 90:
        return "day"
    if days <= 730:
        return "month"
    return "quarter"


def histogram(df: pd.DataFrame, args: HistogramArgs) -> dict:
    s = _series(df, args.column)
    if pd.api.types.is_datetime64_any_dtype(s):
        dt = s.dropna()
        if dt.empty:
            raise ToolError("Aucune valeur de date dans cette colonne")
        bucket = _auto_bucket(dt)
        counts = _bucket(dt, bucket).value_counts().sort_index()
        return {
            "colonne": args.column,
            "type": "date",
            "granularite": bucket,
            "bins": [{"intervalle": _key(k), "effectif": int(v)} for k, v in counts.items()],
        }
    numeric = pd.to_numeric(s, errors="coerce").dropna()
    if numeric.empty:
        raise ToolError("Aucune valeur numérique dans cette colonne")
    counts, bins = pd.cut(numeric, bins=args.bins, include_lowest=True, retbins=True)
    frequent = counts.value_counts(sort=False)
    return {
        "colonne": args.column,
        "type": "numerique",
        "valeurs_numeriques": int(numeric.size),
        "bins": [
            {"intervalle": f"{round(float(bins[i]), 2)} – {round(float(bins[i + 1]), 2)}",
             "effectif": int(frequent.iloc[i])}
            for i in range(len(frequent))
        ],
    }


def value_counts(df: pd.DataFrame, args: ValueCountsArgs) -> dict:
    s = _series(df, args.column)
    if pd.api.types.is_datetime64_any_dtype(s):
        s = s.dropna().dt.strftime("%Y-%m-%d")
    s = s.dropna().astype(str)
    counts = s.value_counts().head(args.top)
    return {
        "colonne": args.column,
        "total_valeurs": int(s.size),
        "valeurs": {str(k): int(v) for k, v in counts.items()},
    }


def describe_dataset(df: pd.DataFrame, args: DescribeDatasetArgs) -> dict:
    """Vue d'ensemble du jeu de données : sujet probable, schéma, échantillon."""
    profile = profile_data(df)
    columns = []
    for name, info in list(profile["colonnes"].items())[: args.max_columns]:
        entry = {
            "nom": name,
            "role": info.get("role"),
            "type": info.get("type"),
            "manquants_pct": info.get("manquants_pct"),
            "uniques": info.get("uniques"),
        }
        if "top" in info:
            entry["valeurs_frequentes"] = info["top"]
        elif "mean" in info:
            entry["stats"] = {k: info.get(k) for k in ("min", "q1", "median", "mean", "q3", "max")}
        elif "exemples" in info:
            entry["exemples"] = info["exemples"]
        elif "min" in info:
            entry["plage"] = {"min": info.get("min"), "max": info.get("max")}
        columns.append(entry)

    sample = df.head(args.sample_rows)
    sample_rows = [
        {str(col): _clean(row[col]) for col in df.columns} for _, row in sample.iterrows()
    ]
    text_columns = [
        name for name, info in profile["colonnes"].items() if info.get("role") == "texte"
    ]
    date_columns = [
        name for name, info in profile["colonnes"].items() if info.get("role") == "date"
    ]
    numeric_columns = [
        name for name, info in profile["colonnes"].items() if info.get("role") == "mesure"
    ]
    category_columns = [
        name for name, info in profile["colonnes"].items() if info.get("role") == "categorie"
    ]
    return {
        "lignes": profile["lignes"],
        "doublons": profile["doublons"],
        "colonnes": columns,
        "colonnes_dates": date_columns,
        "colonnes_numeriques": numeric_columns,
        "colonnes_categories": category_columns,
        "colonnes_texte": text_columns,
        "echantillon": sample_rows,
        "sujet_probable": _guess_topic(profile, df, text_columns),
    }


def _guess_topic(profile: dict, df: pd.DataFrame, text_columns: list[str]) -> str:
    hints = []
    if text_columns:
        for name in text_columns[:2]:
            sample = df[name].dropna().astype(str).head(3).tolist()
            if sample:
                hints.append(f"colonne texte {name}: ex. " + " | ".join(s[:80] for s in sample))
    categories = [
        name for name, info in profile["colonnes"].items()
        if info.get("role") == "categorie" and info.get("top")
    ]
    for name in categories[:3]:
        top = profile["colonnes"][name]["top"]
        hints.append(f"catégorie {name}: " + ", ".join(list(top)[:3]))
    if not hints:
        hints.append("aucune colonne textuelle ; décrire le sujet à partir du schéma et de l'échantillon")
    return hints[0] if len(hints) == 1 else "; ".join(hints)


TOOLS = {
    "query_rows": (query_rows, QueryRowsArgs),
    "aggregate": (aggregate, AggregateArgs),
    "histogram": (histogram, HistogramArgs),
    "value_counts": (value_counts, ValueCountsArgs),
    "describe_dataset": (describe_dataset, DescribeDatasetArgs),
}


def run_tool(df: pd.DataFrame, name: str, raw_args: dict) -> dict:
    if name not in TOOLS:
        raise ToolError(f"Outil inconnu : {name}")
    func, model = TOOLS[name]
    try:
        args = model.model_validate(raw_args or {})
    except Exception:
        raise ToolError("Arguments invalides pour cet outil")
    return func(df, args)


TOOL_DESCRIPTIONS = {
    "query_rows": (
        "Filtrer les lignes selon une colonne et un opérateur (eq, ne, gt, gte, lt, lte, "
        "contains, matches regex, in liste séparée par des virgules, isna, notna). "
        "Compare selon le type de la colonne (nombre, date, texte). Renvoie un échantillon plafonné."
    ),
    "aggregate": (
        "Agréger une colonne numérique (sum, mean, median, min, max, std) ou n'importe quelle "
        "colonne (count, nunique). group_by optionnel ; bucket (hour, day, week, month, quarter, "
        "year) regroupe les dates d'une colonne (group_by, ou column si count/nunique) par période."
    ),
    "histogram": (
        "Distribution en intervalles d'une colonne numérique, ou en périodes d'une colonne de dates."
    ),
    "value_counts": "Compter les valeurs les plus fréquentes d'une colonne (catégories, dates, texte).",
    "describe_dataset": (
        "Décrire le jeu de données : sujet probable, liste des colonnes avec rôles et "
        "statistiques, échantillon de lignes. À utiliser pour toute question générale "
        "(de quoi parlent les données, que contient ce fichier, etc.)."
    ),
}

TOOL_SPECS = [
    {
        "type": "function",
        "function": {
            "name": name,
            "description": TOOL_DESCRIPTIONS[name],
            "parameters": model.model_json_schema(),
        },
    }
    for name, (_, model) in TOOLS.items()
]
