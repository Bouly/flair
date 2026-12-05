"""Garde-fou SQL : l'agent de données ne peut que lire, et seulement dans la base du projet.

Deuxième barrière, côté serveur : la requête est exécutée avec `readonly = 1` (voir store.Db.select).
"""

from __future__ import annotations

import re

WRITE_WORDS = re.compile(
    r"\b(insert|alter|drop|truncate|create|rename|grant|revoke|system|kill|optimize|attach|detach|"
    r"delete|update|exchange|outfile)\b",
    re.IGNORECASE,
)
TABLE_FUNCTIONS = re.compile(
    r"\b(url|file|remote|remotesecure|s3|s3cluster|gcs|hdfs|azureblobstorage|mysql|postgresql|sqlite|"
    r"mongodb|redis|jdbc|odbc|cluster|clusterallreplicas|merge|input|executable|dictionary)\s*\(",
    re.IGNORECASE,
)
TABLE_REFERENCE = re.compile(r"""\b(?:from|join)\s+[`"]?([A-Za-z_]\w*)[`"]?\s*\.\s*[`"]?[A-Za-z_]\w*[`"]?""", re.IGNORECASE)
MAX_ROWS = 200


def check_select(sql: str, database: str) -> str:
    """Rend la requête prête à exécuter, ou lève ValueError en disant pourquoi elle est refusée."""
    query = sql.strip().rstrip(";").strip()
    if not query:
        raise ValueError("requête vide")
    bare = re.sub(r"'(?:[^'\\]|\\.)*'", "''", query)          # on ne juge pas le contenu des chaînes
    if ";" in bare:
        raise ValueError("une seule requête à la fois")
    if not re.match(r"(?is)^(select|with)\b", bare):
        raise ValueError("seules les requêtes SELECT sont permises")
    found = WRITE_WORDS.search(bare) or TABLE_FUNCTIONS.search(bare)
    if found:
        raise ValueError(f"interdit dans une lecture : {found.group(1)}")
    for schema in TABLE_REFERENCE.findall(bare):
        if schema != database:
            raise ValueError(f"lecture hors de la base {database} : {schema}")
    if not re.search(r"(?i)\blimit\s+\d+", bare):
        sep = "\n" if "--" in bare else " "
        query += f"{sep}LIMIT {MAX_ROWS}"
    return query
