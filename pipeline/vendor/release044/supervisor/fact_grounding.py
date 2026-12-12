"""Conservative, independent entailment for explicit catalog statements.

This certificate covers labeled values and explicit construction/material names.
It does not infer bearing row count, infer dimensions from a part number, or
transfer facts from another product on the same page. Unsupported prose stays
unverified; a model's confidence is never used as a substitute.
"""
import math
import re

LABELS = {
    'bore': r'(?:bore|inside diameter|inner diameter|i\.?d\.?)',
    'od': r'(?:outside diameter|outer diameter|o\.?d\.?)',
    'width': r'width', 'diameter': r'(?:shaft diameter|diameter)',
    'length': r'(?:overall length|length)', 'head_diameter': r'head diameter',
    'head_height': r'head height', 'drive_size': r'(?:drive size|hex socket size)',
    'unit_mass_g': r'(?:unit mass|unit weight)',
}
MATERIALS = {
    'steel': r'\b(?:steel|gcr15)\b', 'aluminum': r'\balumini?um\b',
    'brass': r'\bbrass\b', 'PLA': r'\b(?:pla|polylactic acid)\b',
}
BEARINGS = {
    'single_row_deep_groove': r'\bsingle[ -]row\s+(?:deep[ -]groove\s+ball|deep[ -]groove)\s+bearing',
    'radial': r'\bradial\s+(?:ball\s+)?bearing',
    'double_row_angular_contact': r'\bdouble[ -]row\s+angular[ -]contact\s+(?:ball\s+)?bearing',
    'four_point_contact': r'\bfour[ -]point[ -]contact\s+(?:ball\s+)?bearing',
    'crossed_roller': r'\bcrossed[ -]roller\s+bearing',
}


def _token(value, text):
    return re.search(r'(?<![\w-])'+re.escape(value)+r'(?![\w-])', text, re.I) is not None


def explicit_fact(request, fact):
    """Return (certified, reason) without consulting any LLM-written explanation.

    Quotes must carry the exact selected stock identifier. This intentionally
    excludes unrelated product carousels and unbound generic descriptions.
    A future structured-table adapter can provide additional proof families.
    """
    quote=fact['quote'];field=fact['dimension'];value=fact['value'];sku=request['sku']
    if not sku or not _token(sku,quote):return False,'Quote lacks the exact selected stock identifier'
    identifiers=re.findall(r'\b(?:sku|part(?: number| no\.?)?|model)\s*[:#=]\s*([\w.-]+)',quote,re.I)
    if any(x.casefold()!=sku.casefold() for x in identifiers):
        return False,'Quote mixes different stock identifiers'
    if re.search(r'\b(?:not|no|without|except|unverified|unknown|may|might)\b',quote,re.I):
        return False,'Negated, conditional or uncertain text has no affirmative certificate'
    if field=='selected_variant':
        return (value is None,'Identity requires a null-valued exact-stock quote')
    if field=='material':
        if value not in MATERIALS:return False,'Unsupported material value'
        # A mention such as "for use with steel shafts" is not its material.
        clauses=re.findall(r'(?:^|[;,.\n])\s*material\s*[:=]\s*([^;,.\n]+)',quote,re.I)
        found={k for clause in clauses for k,p in MATERIALS.items() if re.search(p,clause,re.I)}
        return (found=={value},'Material must be explicitly labeled and unique within the stock quote')
    if field=='bearing_type':
        if value not in BEARINGS:return False,'Unsupported bearing construction value'
        clauses=re.split(r'[;\n]',quote)
        found={k for clause in clauses for k,p in BEARINGS.items()
               if re.match(r'^\s*(?:(?:bearing type|construction)\s*[:=]\s*)?'+p,clause,re.I)}
        return (found=={value},'Bearing construction must be explicit; row count cannot be inferred')
    if field not in LABELS:return False,'Unsupported dimension'
    if isinstance(value,bool) or not isinstance(value,(float,int)) or not math.isfinite(value) or value<=0:
        return False,'Dimension must be a finite positive scalar'
    units=r'(g|grams?)' if field=='unit_mass_g' else r'(mm|millimet(?:er|re)s?|inches|inch|in\.)'
    # A preceding word cannot turn "head diameter" into "diameter", nor can
    # a signed/approximate value become a certified positive exact dimension.
    pattern=r'(?<![\w-])'+LABELS[field]+r'\s*[:=]?\s*(\d+(?:\.\d+)?)\s*'+units+r'(?!\w)'
    found=[]
    for match in re.finditer(pattern,quote,re.I):
        before=quote[:match.start()].rstrip()
        if before and before[-1] not in ';,.:\n':
            # Typical "SKU A: bore 3 mm" is allowed by the colon; prose can
            # still be extracted, but needs a different certificate family.
            continue
        number=float(match.group(1));unit=match.group(2).lower()
        found.append(number*(25.4 if unit.startswith('in') else 1.))
    return (bool(found) and all(math.isclose(x,value,rel_tol=1e-12,abs_tol=1e-12) for x in found),
            'Value must match every explicitly labeled dimension in the exact-stock quote')
