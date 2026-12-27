from __future__ import annotations

from .f3d_gbi import (
    GfxMatWriteMethod,
    SPGeometryMode,
    SPLoadGeometryMode,
    SPSetGeometryMode,
    SPClearGeometryMode,
)


def get_geo_cmds(
    clear_modes: set[str], set_modes: set[str], is_ex2: bool, matWriteMethod: GfxMatWriteMethod
) -> tuple[
    list[SPLoadGeometryMode | SPGeometryMode | SPSetGeometryMode | SPClearGeometryMode],
    list[SPGeometryMode | SPSetGeometryMode | SPClearGeometryMode],
]:
    set_modes, clear_modes = set(set_modes), set(clear_modes)
    if len(clear_modes) == 0 and len(set_modes) == 0:
        return ([], [])
    if is_ex2:
        if matWriteMethod == GfxMatWriteMethod.WriteAll:
            return ([SPLoadGeometryMode(set_modes)], [])
        elif len(set_modes) > 0 and len(clear_modes) > 0:
            return ([SPGeometryMode(clear_modes, set_modes)], [SPGeometryMode(set_modes, clear_modes)])
    material, revert = [], []
    if len(set_modes) > 0:
        material.append(SPSetGeometryMode(set_modes))
        revert.append(SPClearGeometryMode(set_modes))
    if len(clear_modes) > 0:
        material.append(SPClearGeometryMode(clear_modes))
        revert.append(SPSetGeometryMode(clear_modes))
    return (material, revert)
