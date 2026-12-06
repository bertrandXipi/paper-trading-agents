"""Validation minimale de JSON Schema (sous-ensemble utilisé par le projet), sans dépendance.

Mots-clés pris en charge : type, properties, required, additionalProperties (false), enum, const,
minimum, maximum, exclusiveMinimum, minLength, maxLength, pattern, items, minItems, maxItems.
Un mot-clé non pris en charge lève une erreur : un schéma ne peut pas être plus permissif par oubli.
"""
import re

TYPES = {
    "object": dict, "array": list, "string": str, "boolean": bool,
    "integer": int, "number": (int, float), "null": type(None),
}
CONNUS = {"type", "properties", "required", "additionalProperties", "enum", "const", "minimum",
          "maximum", "exclusiveMinimum", "minLength", "maxLength", "pattern", "items",
          "minItems", "maxItems", "description", "title", "$schema", "$id"}


class SchemaInvalide(ValueError):
    pass


def _type_ok(valeur, attendu):
    if isinstance(attendu, list):
        return any(_type_ok(valeur, t) for t in attendu)
    if attendu in ("integer", "number") and isinstance(valeur, bool):
        return False  # True n'est pas un nombre
    return isinstance(valeur, TYPES[attendu])


def erreurs(valeur, schema, chemin="$"):
    """Liste des écarts entre `valeur` et `schema` (vide = conforme)."""
    inconnus = set(schema) - CONNUS
    if inconnus:
        raise SchemaInvalide(f"mot-clé non pris en charge : {sorted(inconnus)}")
    e = []
    if "type" in schema and not _type_ok(valeur, schema["type"]):
        return [f"{chemin} : type {type(valeur).__name__}, attendu {schema['type']}"]
    if "const" in schema and valeur != schema["const"]:
        e.append(f"{chemin} : vaut {valeur!r}, attendu {schema['const']!r}")
    if "enum" in schema and valeur not in schema["enum"]:
        e.append(f"{chemin} : {valeur!r} hors de {schema['enum']}")
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        if "minimum" in schema and valeur < schema["minimum"]:
            e.append(f"{chemin} : {valeur} < minimum {schema['minimum']}")
        if "maximum" in schema and valeur > schema["maximum"]:
            e.append(f"{chemin} : {valeur} > maximum {schema['maximum']}")
        if "exclusiveMinimum" in schema and valeur <= schema["exclusiveMinimum"]:
            e.append(f"{chemin} : {valeur} ≤ {schema['exclusiveMinimum']}")
    if isinstance(valeur, str):
        if "minLength" in schema and len(valeur) < schema["minLength"]:
            e.append(f"{chemin} : texte trop court")
        if "maxLength" in schema and len(valeur) > schema["maxLength"]:
            e.append(f"{chemin} : texte trop long ({len(valeur)} > {schema['maxLength']})")
        if "pattern" in schema and not re.fullmatch(schema["pattern"], valeur):
            e.append(f"{chemin} : {valeur!r} ne suit pas le motif {schema['pattern']}")
    if isinstance(valeur, list):
        if "minItems" in schema and len(valeur) < schema["minItems"]:
            e.append(f"{chemin} : moins de {schema['minItems']} éléments")
        if "maxItems" in schema and len(valeur) > schema["maxItems"]:
            e.append(f"{chemin} : plus de {schema['maxItems']} éléments")
        if "items" in schema:
            for i, v in enumerate(valeur):
                e += erreurs(v, schema["items"], f"{chemin}[{i}]")
    if isinstance(valeur, dict):
        props = schema.get("properties", {})
        for cle in schema.get("required", []):
            if cle not in valeur:
                e.append(f"{chemin} : champ manquant « {cle} »")
        if schema.get("additionalProperties") is False:
            for cle in valeur:
                if cle not in props:
                    e.append(f"{chemin} : champ inconnu « {cle} »")
        for cle, sous in props.items():
            if cle in valeur:
                e += erreurs(valeur[cle], sous, f"{chemin}.{cle}")
    return e
