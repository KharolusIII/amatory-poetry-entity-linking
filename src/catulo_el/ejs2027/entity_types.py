"""Compound labels retain their literal and contextual roles."""


def project_type(label, view="exact"):
    parts = tuple(part.strip() for part in label.split(";"))
    if view == "exact":
        return label
    if view == "literal":
        return parts[0]
    if view == "contextual":
        return parts[-1]
    raise ValueError(f"Unknown entity-type view: {view}")


def matches_type(reference, prediction, view="any_of"):
    if view == "any_of":
        return prediction == reference or prediction in {part.strip() for part in reference.split(";")}
    return prediction == project_type(reference, view)
