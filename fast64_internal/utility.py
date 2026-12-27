from pathlib import Path
import bpy, random, string, os, math, traceback, os, mathutils, ast, operator, inspect
from math import pi, ceil
from mathutils import *

from typing import Callable, Iterable, Any, Optional, Tuple, TypeVar
from bpy.types import UILayout, Scene, World, Object
from bpy.props import FloatVectorProperty

CollectionProperty = Any  # collection prop as defined by using bpy.props.CollectionProperty


class PluginError(Exception):
    # arguments for exception processing
    exc_halt = "exc_halt"
    exc_warn = "exc_warn"

    """
    because exceptions generally go through multiple funcs
    and layers, the easiest way to check if we have an exception
    of a certain type is to check for our input string
    """

    @classmethod
    def check_exc_warn(self, exc):
        for arg in exc.args:
            if type(arg) is str and self.exc_warn in arg:
                return True
        return False


class Matrix4x4Property(bpy.types.PropertyGroup):  # blender's matrix subtype is broken :))))
    row0: FloatVectorProperty(size=4, default=(1, 0, 0, 0))
    row1: FloatVectorProperty(size=4, default=(0, 1, 0, 0))
    row2: FloatVectorProperty(size=4, default=(0, 0, 1, 0))
    row3: FloatVectorProperty(size=4, default=(0, 0, 0, 1))

    def to_matrix(self):
        return mathutils.Matrix((tuple(self.row0), tuple(self.row1), tuple(self.row2), tuple(self.row3)))

    def from_matrix(self, matrix: mathutils.Matrix):
        for i in range(4):
            setattr(self, f"row{i}", tuple(matrix[i]))

    def draw_props(self, layout: UILayout):
        layout.label(text="Row: → | Column: ↓", icon="INFO")
        for i in range(4):
            layout.row().prop(self, f"row{i}", text="")


# default indentation to use when writing to decomp files
indent = " " * 4


axis_enums = [
    ("X", "X", "X"),
    ("Y", "Y", "Y"),
    ("-X", "-X", "-X"),
    ("-Y", "-Y", "-Y"),
]


# bpy.context.mode returns the keys here, while the values are required by bpy.ops.object.mode_set
CONTEXT_MODE_TO_MODE_SET = {
    "PAINT_VERTEX": "VERTEX_PAINT",
    "PAINT_WEIGHT": "WEIGHT_PAINT",
    "PAINT_TEXTURE": "TEXTURE_PAINT",
    "PARTICLE": "PARTICLE_EDIT",
    "EDIT_GREASE_PENCIL": "EDIT_GPENCIL",
}


def get_mode_set_from_context_mode(context_mode: str):
    if context_mode in CONTEXT_MODE_TO_MODE_SET:
        return CONTEXT_MODE_TO_MODE_SET[context_mode]
    elif context_mode.startswith("EDIT"):
        return "EDIT"
    else:
        return context_mode


def isPowerOf2(n):
    return (n & (n - 1) == 0) and n != 0


def log2iRoundDown(n):
    assert n > 0
    return int(math.floor(math.log2(n)))


def log2iRoundUp(n):
    assert n > 0
    return int(math.ceil(math.log2(n)))


def roundDownToPowerOf2(n):
    return 1 << log2iRoundDown(n)


def roundUpToPowerOf2(n):
    return 1 << log2iRoundUp(n)


def readFile(filepath):
    datafile = open(filepath, "r", newline="\n", encoding="utf-8")
    data = datafile.read()
    datafile.close()
    return data


def setActiveObject(obj: bpy.types.Object):
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def deselectAllObjects():
    for obj in bpy.data.objects:
        obj.select_set(False)


def selectSingleObject(obj: bpy.types.Object):
    deselectAllObjects()
    setActiveObject(obj)


def getFMeshName(vertexGroup, namePrefix, drawLayer, isSkinned):
    fMeshName = toAlnum(namePrefix + ("_" if namePrefix != "" else "") + vertexGroup)
    if isSkinned:
        fMeshName += "_skinned"
    fMeshName += "_mesh"
    if drawLayer is not None:
        fMeshName += "_layer_" + str(drawLayer)
    return fMeshName


def checkUniqueBoneNames(fModel, name, vertexGroup):
    if name in fModel.meshes:
        raise PluginError(
            vertexGroup
            + " has already been processed. Make "
            + "sure this bone name is unique, even across all switch option "
            + "armatures, and that any integer keys are not strings."
        )


def getGroupNameFromIndex(obj, index):
    for group in obj.vertex_groups:
        if group.index == index:
            return group.name
    return None


def copyPropertyCollection(from_prop, to_prop, do_clear: bool = True):
    if do_clear:
        to_prop.clear()
    for item in from_prop:
        newItem = to_prop.add()
        if isinstance(item, bpy.types.PropertyGroup):
            copyPropertyGroup(item, newItem)
        elif type(item).__name__ == "bpy_prop_collection_idprop":
            copyPropertyCollection(item, newItem)
        else:
            newItem = item


def copyPropertyGroup(from_prop, to_prop):
    for sub_value_attr in from_prop.bl_rna.properties.keys():
        if sub_value_attr == "rna_type":
            continue
        sub_value = getattr(from_prop, sub_value_attr)
        if isinstance(sub_value, bpy.types.PropertyGroup):
            copyPropertyGroup(sub_value, getattr(to_prop, sub_value_attr))
        elif type(sub_value).__name__ == "bpy_prop_collection_idprop":
            newCollection = getattr(to_prop, sub_value_attr)
            copyPropertyCollection(sub_value, newCollection)
        else:
            setattr(to_prop, sub_value_attr, sub_value)


def get_attr_or_property(prop: dict | object, attr: str, newProp: dict | object):
    """Safely get an attribute or old dict property"""
    val = getattr(prop, attr, prop.get(attr))

    # might be a dead enum that needs to be mapped back
    if type(val) is int:
        try:
            newPropDef: bpy.types.Property = newProp.bl_rna.properties[attr]
            if "Enum" in newPropDef.bl_rna.name:  # Should be "Enum Definition"
                # change type hint to proper type
                newPropDef: bpy.types.EnumProperty = newPropDef
                return newPropDef.enum_items[val].identifier
            elif "Bool" in newPropDef.bl_rna.name:  # Should be "Boolean Definition"
                return bool(val)
        except Exception as e:
            pass
    return val


def iter_prop(prop):
    """Return iterable keys or attributes"""
    if isinstance(prop, bpy.types.PropertyGroup):
        return prop.bl_rna.properties.keys()
    elif type(prop).__name__ == "bpy_prop_collection_idprop":
        return prop
    elif type(prop).__name__ == "IDPropertyGroup":
        return prop.keys()

    return prop


def recursiveCopyOldPropertyGroup(oldProp, newProp):
    """Recursively go through an old property group, copying to the new one"""
    for sub_value_attr in iter_prop(oldProp):
        if sub_value_attr == "rna_type":
            continue
        sub_value = get_attr_or_property(oldProp, sub_value_attr, newProp)
        new_value = get_attr_or_property(newProp, sub_value_attr, newProp)

        if isinstance(new_value, bpy.types.PropertyGroup) or type(new_value).__name__ in (
            "bpy_prop_collection_idprop",
            "IDPropertyGroup",
        ):
            newCollection = getattr(newProp, sub_value_attr)
            recursiveCopyOldPropertyGroup(sub_value, newCollection)
        else:
            try:
                setattr(newProp, sub_value_attr, sub_value)
            except Exception as e:
                print(e)


def propertyCollectionEquals(oldProp, newProp):
    if len(oldProp) != len(newProp):
        print("Unequal size: " + str(oldProp) + " " + str(len(oldProp)) + ", " + str(newProp) + str(len(newProp)))
        return False

    equivalent = True
    for i in range(len(oldProp)):
        item = oldProp[i]
        newItem = newProp[i]
        if isinstance(item, bpy.types.PropertyGroup):
            equivalent &= propertyGroupEquals(item, newItem)
        elif type(item).__name__ == "bpy_prop_collection_idprop":
            equivalent &= propertyCollectionEquals(item, newItem)
        else:
            try:
                iterator = iter(item)
            except TypeError:
                isEquivalent = newItem == item
            else:
                isEquivalent = tuple([i for i in newItem]) == tuple([i for i in item])
            if not isEquivalent:
                pass  # print("Not equivalent: " + str(item) + " " + str(newItem))
            equivalent &= isEquivalent

    return equivalent


def propertyGroupEquals(oldProp, newProp):
    equivalent = True
    for sub_value_attr in oldProp.bl_rna.properties.keys():
        if sub_value_attr == "rna_type":
            continue
        sub_value = getattr(oldProp, sub_value_attr)
        if isinstance(sub_value, bpy.types.PropertyGroup):
            equivalent &= propertyGroupEquals(sub_value, getattr(newProp, sub_value_attr))
        elif type(sub_value).__name__ == "bpy_prop_collection_idprop":
            newCollection = getattr(newProp, sub_value_attr)
            equivalent &= propertyCollectionEquals(sub_value, newCollection)
        else:
            newValue = getattr(newProp, sub_value_attr)
            try:
                iterator = iter(newValue)
            except TypeError:
                isEquivalent = newValue == sub_value
            else:
                isEquivalent = tuple([i for i in newValue]) == tuple([i for i in sub_value])

            if not isEquivalent:
                pass  # print("Not equivalent: " + str(sub_value) + " " + str(newValue) + " " + str(sub_value_attr))
            equivalent &= isEquivalent

    return equivalent


def writeCDataSourceOnly(data, sourcePath):
    sourceFile = open(sourcePath, "w", newline="\n", encoding="utf-8")
    sourceFile.write(data.source)
    sourceFile.close()


def writeCDataHeaderOnly(data, headerPath):
    headerFile = open(headerPath, "w", newline="\n", encoding="utf-8")
    headerFile.write(data.header)
    headerFile.close()


class CData:
    def __init__(self):
        self.source = ""
        self.header = ""

    def append(self, other):
        self.source += other.source
        self.header += other.header


class CScrollData(CData):
    """This class contains a list of function names, so that the top level scroll function can call all of them."""

    def __init__(self):
        self.functionCalls: list[str] = []
        """These function names are all called in one top level scroll function."""

        self.topLevelScrollFunc: str = ""
        """This function is the final one that calls all the others."""

        CData.__init__(self)

    def append(self, other):
        if isinstance(other, CScrollData):
            self.functionCalls.extend(other.functionCalls)
        CData.append(self, other)

    def hasScrolling(self):
        return len(self.functionCalls) > 0


def getObjectFromData(data):
    for obj in bpy.data.objects:
        if obj.data == data:
            return obj
    return None


def getTabbedText(text, tabCount):
    return text.replace("\n", "\n" + "\t" * tabCount)


def getRGBA16Tuple(color):
    return (
        ((int(round(color[0] * 0x1F)) & 0x1F) << 11)
        | ((int(round(color[1] * 0x1F)) & 0x1F) << 6)
        | ((int(round(color[2] * 0x1F)) & 0x1F) << 1)
        | (1 if color[3] > 0.5 else 0)
    )


RGB_TO_LUM_COEF = mathutils.Vector([0.2126729, 0.7151522, 0.0721750])


def colorToLuminance(color: mathutils.Color | list[float] | Vector):
    # https://github.com/blender/blender/blob/594f47ecd2d5367ca936cf6fc6ec8168c2b360d0/intern/cycles/render/shader.cpp#L387
    # These coefficients are used by Blender, so we use them as well for parity between Fast64 exports and Blender color conversions
    return RGB_TO_LUM_COEF.dot(color[:3])


def getIA16Tuple(color):
    intensity = colorToLuminance(color[0:3])
    alpha = color[3]
    return (int(round(intensity * 0xFF)) << 8) | int(alpha * 0xFF)


def cast_integer(value: int, bits: int, signed: bool):
    wrap = 1 << bits
    value %= wrap
    return value - wrap if signed and value & (1 << (bits - 1)) else value


to_s16 = lambda x: cast_integer(round(x), 16, True)


def int_from_s16(value: int) -> int:
    value &= 0xFFFF
    if value >= 0x8000:
        value -= 0x10000
    return value


def int_from_s16_str(value: str) -> int:
    return int_from_s16(int(value, 0))


def float_from_u16_str(value: str) -> float:
    return float(int(value, 0)) / (2**16)


def raisePluginError(operator, exception):
    print(traceback.format_exc())
    if bpy.context.scene.fullTraceback:
        operator.report({"ERROR"}, traceback.format_exc())
    else:
        operator.report({"ERROR"}, str(exception))


def translation_rotation_from_mtx(mtx: mathutils.Matrix):
    """Strip scale from matrix"""
    t, r, _ = mtx.decompose()
    return Matrix.Translation(t) @ r.to_matrix().to_4x4()


def attemptModifierApply(modifier):
    try:
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    except Exception as e:
        print("Skipping modifier " + str(modifier.name))

    # obj.select_set(True)
    # bpy.context.view_layer.objects.active = obj


def applyRotation(objs: Iterable[Object], angle: float, axis: str):
    """Each object will only apply this rotation once"""
    rot_mat = Matrix.Rotation(angle, 4, axis).inverted()

    objs = set(objs)
    for obj in objs:
        # rotate object
        obj.matrix_world = rot_mat @ obj.matrix_world
        bpy.context.view_layer.update()

        original_basis = obj.matrix_basis.copy()
        local_loc = original_basis.translation.copy()

        bake_matrix = original_basis.copy()
        # don´t apply translation to the mesh
        bake_matrix.translation = (0, 0, 0)
        obj.matrix_basis = Matrix.Translation(local_loc)

        # apply transformations
        if obj.data is not None:
            if hasattr(obj.data, "transform"):
                obj.data.transform(bake_matrix)
            if hasattr(obj.data, "update"):
                obj.data.update()

        for child in obj.children:  # apply the same matrix we applied to the mesh to the children's transforms
            child.matrix_local = bake_matrix @ child.matrix_local
        bpy.context.view_layer.update()


def getObjectQuaternion(obj):
    if obj.rotation_mode == "QUATERNION":
        rotation = mathutils.Quaternion(obj.rotation_quaternion)
    elif obj.rotation_mode == "AXIS_ANGLE":
        rotation = mathutils.Quaternion(obj.rotation_axis_angle)
    else:
        rotation = mathutils.Euler(obj.rotation_euler, obj.rotation_mode).to_quaternion()
    return rotation


def tempName(name):
    letters = string.digits
    return name + "_temp" + "".join(random.choice(letters) for i in range(10))


def enum_label_split(layout, name, data, prop, enumItems):
    split = layout.split(factor=0.5)
    split.label(text=name)
    split.enum_item_name(data, prop, enumItems)


def prop_split(layout, data, field, name, **prop_kwargs):
    split = layout.split(factor=0.5)
    split.label(text=name)
    split.prop(data, field, text="", **prop_kwargs)


def multilineLabel(layout: UILayout, text: str, icon: str = "NONE"):
    layout = layout.column()
    for i, line in enumerate(text.split("\n")):
        r = layout.row()
        r.label(text=line, icon=icon if i == 0 else "NONE")
        r.scale_y = 0.75


def draw_and_check_tab(
    layout: UILayout, data, proprety: str, text: Optional[str] = None, icon: Optional[str] = None
) -> bool:
    row = layout.row(align=True)
    tab = getattr(data, proprety)
    tria_icon = "TRIA_DOWN" if tab else "TRIA_RIGHT"
    if icon is not None:
        row.prop(data, proprety, icon=tria_icon, text="")
    row.prop(data, proprety, icon=tria_icon if icon is None else icon, text=text)
    if tab:
        layout.separator()
    return tab


def run_and_draw_errors(layout: UILayout, func, *args):
    try:
        func(*args)
        return True
    except Exception as e:
        multilineLabel(layout.box(), str(e), "ERROR")
        return False


def path_checks(path: str, empty="Empty path.", doesnt_exist="Path {}does not exist.", include_path=True):
    path_in_error = f'"{path}" ' if include_path else ""
    if path == "":
        raise PluginError(empty)
    elif not os.path.exists(path):
        raise FileNotFoundError(doesnt_exist.format(path_in_error))


def filepath_checks(
    path: str,
    empty="Empty path.",
    doesnt_exist="File {}does not exist.",
    not_a_file="Path {}is not a file.",
    include_path=True,
):
    path_checks(path, empty, doesnt_exist, include_path)
    if not os.path.isfile(path):
        raise IsADirectoryError(not_a_file.format(f'"{path}" ' if include_path else ""))


def filepath_ui_warnings(
    layout: bpy.types.UILayout,
    path: str,
    empty="Empty path.",
    doesnt_exist="File does not exist.",
    not_a_file="Path is not a file.",
):
    return run_and_draw_errors(layout, filepath_checks, path, empty, doesnt_exist, not_a_file, False)


def toAlnum(name: str, exceptions=[]):
    if name is None or name == "":
        return None
    for i in range(len(name)):
        if not name[i].isalnum() and not name[i] in exceptions:
            name = name[:i] + "_" + name[i + 1 :]
    if name[0].isdigit():
        name = "_" + name
    return name


def get64bitAlignedAddr(address):
    endNibble = hex(address)[-1]
    if endNibble != "0" and endNibble != "8":
        address = ceil(address / 8) * 8
    return address


def getNameFromPath(path, removeExtension=False):
    if path[:2] == "//":
        path = path[2:]
    name = os.path.basename(path)
    if removeExtension:
        name = os.path.splitext(name)[0]
    return toAlnum(name, ["-", "."])


def gammaCorrect(linearColor):
    return list(mathutils.Color(linearColor[:3]).from_scene_linear_to_srgb())


def s_rgb_alpha_1_tuple(linearColor):
    s_rgb = gammaCorrect(linearColor)
    s_rgb.append(1.0)
    return tuple(s for s in s_rgb)


def gammaCorrectValue(linearValue):
    # doesn't need to use `colorToLuminance` since all values are the same
    return mathutils.Color((linearValue, linearValue, linearValue)).from_scene_linear_to_srgb().v


def gammaInverse(sRGBColor):
    return list(mathutils.Color(sRGBColor[:3]).from_srgb_to_scene_linear())


def gammaInverseValue(sRGBValue):
    # doesn't need to use `colorToLuminance` since all values are the same
    return mathutils.Color((sRGBValue, sRGBValue, sRGBValue)).from_srgb_to_scene_linear().v


def exportColor(lightColor):
    return [scaleToU8(value) for value in gammaCorrect(lightColor)]


def get_clean_color(color: list, include_alpha=False, round_color=True, srgb_to_linear=False) -> list:
    color = list(color)
    if srgb_to_linear:
        color = gammaCorrect(color[:3]) + color[3:]
    color = color[: 4 if include_alpha else 3]
    if include_alpha and len(color) < 4:
        color = color + [1.0]
    return tuple(round(channel, 4) if round_color else channel for channel in color)


def printBlenderMessage(msgSet, message, blenderOp):
    if blenderOp is not None:
        blenderOp.report(msgSet, message)
    else:
        print(message)


def intToHex(value, byte_size=4, signed=True):
    value = int(value)
    return format(value if signed else cast_integer(value, byte_size * 8, False), f"#0{(byte_size * 2 + 2)}x")


def intToBytes(value, byteSize):
    return bytes.fromhex(intToHex(value, byteSize)[2:])


# int input
# returns bytes, usually used for writing new segmented addresses
def encodeSegmentedAddr(address, segmentData):
    segment = getSegment(address, segmentData)
    segmentStart = segmentData[segment][0]

    segmentedAddr = address - segmentStart
    return intToBytes(segment, 1) + intToBytes(segmentedAddr, 3)


def getSegment(address, segmentData):
    for segment, interval in segmentData.items():
        if address in range(*interval):
            return segment

    raise PluginError("Address " + hex(address) + " is not found in any of the provided segments.")


# Rotation


def getObjDirectionVec(obj, toExport: bool):
    rotation = getObjectQuaternion(obj)
    if toExport:
        spaceRot = mathutils.Euler((-pi / 2, 0, 0)).to_quaternion()
        rotation = spaceRot @ rotation
    normal = (rotation @ mathutils.Vector((0, 0, 1))).normalized()
    return normal


# convert 32 bit (8888) to 16 bit (5551) color
def convert32to16bitRGBA(oldPixel):
    if oldPixel[3] > 127:
        alpha = 1
    else:
        alpha = 0
    newPixel = (oldPixel[0] >> 3) << 11 | (oldPixel[1] >> 3) << 6 | (oldPixel[2] >> 3) << 1 | alpha
    return newPixel.to_bytes(2, "big")


# convert normalized RGB values to bytes (0-255)
def convertRGB(normalizedRGB):
    return bytearray([int(normalizedRGB[0] * 255), int(normalizedRGB[1] * 255), int(normalizedRGB[2] * 255)])


# convert normalized RGB values to bytes (0-255)
def convertRGBA(normalizedRGBA):
    return bytearray(
        [
            int(normalizedRGBA[0] * 255),
            int(normalizedRGBA[1] * 255),
            int(normalizedRGBA[2] * 255),
            int(normalizedRGBA[3] * 255),
        ]
    )


def vector3ComponentMultiply(a, b):
    return mathutils.Vector((a.x * b.x, a.y * b.y, a.z * b.z))


# Position values are signed shorts.
def convertPosition(position):
    positionShorts = [int(floatValue) for floatValue in position]
    F3DPosition = bytearray(0)
    for shortData in [shortValue.to_bytes(2, "big", signed=True) for shortValue in positionShorts]:
        F3DPosition.extend(shortData)
    return F3DPosition


# UVs in F3D are a fixed point short: s10.5 (hence the 2**5)
# fixed point is NOT exponent+mantissa, it is integer+fraction
def convertUV(normalizedUVs, textureWidth, textureHeight):
    # print(str(normalizedUVs[0]) + " - " + str(normalizedUVs[1]))
    F3DUVs = convertFloatToFixed16Bytes(normalizedUVs[0] * textureWidth) + convertFloatToFixed16Bytes(
        normalizedUVs[1] * textureHeight
    )
    return F3DUVs


def convertFloatToFixed16Bytes(value):
    value *= 2**5
    value = min(max(value, -(2**15)), 2**15 - 1)

    return int(round(value)).to_bytes(2, "big", signed=True)


def convertFloatToFixed16(value):
    return int(round(value * (2**5)))

    # We want support for large textures with 32 bit UVs
    # value *= 2**5
    # value = min(max(value, -2**15), 2**15 - 1)
    # return int.from_bytes(
    # 	int(round(value)).to_bytes(2, 'big', signed = True), 'big')


def scaleToU8(val):
    return min(int(round(val * 0xFF)), 255)


def normToSigned8Vector(normal):
    return [int.from_bytes(int(value * 127).to_bytes(1, "big", signed=True), "big") for value in normal]


def unpackNormalS8(packedNormal: int) -> Tuple[int, int, int]:
    assert isinstance(packedNormal, int) and packedNormal >= 0 and packedNormal <= 0xFFFF
    if bpy.context.scene.packed_normals_algorithm == "565":
        x = packedNormal & 0xF800
        y = (packedNormal & 0x07E0) << 5
        z = (packedNormal & 0x001F) << 11
        x, y, z = tuple(map(lambda n: (n - 0x10000 if n & 0x8000 else n), (x, y, z)))
    elif bpy.context.scene.packed_normals_algorithm == "Octahedral":
        xo, yo = packedNormal >> 8, packedNormal & 0xFF
        # This is following the instructions in F3DEX3
        x, y = xo & 0x7F, yo & 0x7F
        z = x + y
        zNeg = bool(z & 0x80)
        x2, y2 = x ^ 0x7F, y ^ 0x7F  # this is actually producing 7F - x, 7F - y
        z = z ^ 0x7F  # 7F - x - y; using xor saves an instruction and a register on the RSP
        if zNeg:
            x, y = x2, y2
        x, y = -x if xo & 0x80 else x, -y if yo & 0x80 else y
        z = z - 0x100 if z & 0x80 else z
        assert abs(x) + abs(y) + abs(z) == 127
    else:
        raise PluginError("Invalid packed normals algorithm")
    return x, y, z


def unpackNormal(packedNormal: int) -> Vector:
    # Convert constant-L1 norm to standard L2 norm
    return Vector(unpackNormalS8(packedNormal)).normalized()


def packNormal(normal: Vector) -> int:
    if bpy.context.scene.packed_normals_algorithm == "565":

        def convertComponent(v: float, range: int):
            v = int(round(v * float(range)))
            v = min(max(v, -range), range - 1)
            v = v if v >= 0 else v + 2 * range
            return v

        x = convertComponent(normal[0], 16) << 11
        y = convertComponent(normal[1], 32) << 5
        z = convertComponent(normal[2], 16)
        assert (x & y) == 0 and (y & z) == 0 and (x & z) == 0
        packedNormal = x | y | z
        assert packedNormal >= 0 and packedNormal <= 0xFFFF
    elif bpy.context.scene.packed_normals_algorithm == "Octahedral":
        # Convert standard normal to constant-L1 normal
        assert len(normal) == 3
        l1norm = abs(normal[0]) + abs(normal[1]) + abs(normal[2])
        xo, yo, zo = tuple([int(round(a * 127.0 / l1norm)) for a in normal])
        if abs(xo) + abs(yo) > 127:
            yo = int(math.copysign(127 - abs(xo), yo))
        zo = int(math.copysign(127 - abs(xo) - abs(yo), zo))
        assert abs(xo) + abs(yo) + abs(zo) == 127
        # Pack normals
        xsign, ysign = xo & 0x80, yo & 0x80
        x, y = abs(xo), abs(yo)
        if zo < 0:
            x, y = 0x7F - x, 0x7F - y
        x, y = x | xsign, y | ysign
        packedNormal = x << 8 | y
        # The only error is in the float to int rounding above. The packing and unpacking
        # will precisely restore the original int values.
        assert (xo, yo, zo) == unpackNormalS8(packedNormal)
    else:
        raise PluginError("Invalid packed normals algorithm")
    return packedNormal


def getRgbNormalSettings(f3d_mat: "F3DMaterialProperty") -> Tuple[bool, bool, bool]:
    rdp_settings = f3d_mat.rdp_settings
    has_packed_normals = bpy.context.scene.f3d_type == "F3DEX3" and rdp_settings.g_packed_normals
    has_rgb = not rdp_settings.g_lighting or has_packed_normals
    has_normal = rdp_settings.g_lighting
    return has_rgb, has_normal, has_packed_normals


def byteMask(data, offset, amount):
    return bitMask(data, offset * 8, amount * 8)


def bitMask(data, offset, amount):
    return (~(-1 << amount) << offset & data) >> offset


def is_bit_active(x: int, index: int):
    return ((x >> index) & 1) == 1


def read16bitRGBA(data):
    r = bitMask(data, 11, 5) / ((2**5) - 1)
    g = bitMask(data, 6, 5) / ((2**5) - 1)
    b = bitMask(data, 1, 5) / ((2**5) - 1)
    a = bitMask(data, 0, 1) / ((2**1) - 1)

    return [r, g, b, a]


def get_blender_to_game_scale(context):
    return context.scene.hm64_bk64_scale


def get_material_from_context(context: bpy.types.Context):
    """Safely check if the context has a valid material and return it"""
    try:
        if type(getattr(context, "material", None)) == bpy.types.Material:
            return context.material
        return context.material_slot.material
    except:
        return None


def lightDataToObj(lightData):
    for obj in bpy.context.scene.objects:
        if obj.data == lightData:
            return obj
    raise PluginError(
        f'Referencing a light ("{lightData.name}") that is no longer in the scene (i.e. has been deleted).'
    )


def getTextureSuffixFromFormat(texFmt: str, ciFmt: str | None, isPalette: bool):
    if bpy.context.scene.fast64.settings.texture_name_includes_ci_format:
        if ciFmt:
            fmtName = f"{texFmt}_{ciFmt}"
        else:
            fmtName = texFmt
    else:
        if isPalette:
            if ciFmt is None:
                raise PluginError("Internal error, getTextureSuffixFromFormat required ciFmt but wasn't specified")
            fmtName = ciFmt
        else:
            fmtName = texFmt

    return fmtName.lower()


binOps = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Mod: operator.mod,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.RShift: operator.rshift,
    ast.BitOr: operator.or_,
    ast.BitAnd: operator.and_,
    ast.BitXor: operator.xor,
    ast.Pow: operator.pow,
    ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg,
    ast.UAdd: lambda a: a,
}


def prop_group_to_json(prop_group, blacklist: list[str] = None, whitelist: list[str] = None):
    blacklist = ["rna_type", "name"] + (blacklist or [])

    def prop_to_json(prop):
        if isinstance(prop, list) or type(prop).__name__ == "bpy_prop_collection_idprop":
            prop = list(prop)
            for index, value in enumerate(prop):
                prop[index] = prop_to_json(value)
            return prop
        elif isinstance(prop, Color):
            return get_clean_color(prop)
        elif hasattr(prop, "to_list"):  # for IDPropertyArray classes
            return prop.to_list()
        elif type(prop).__name__ == "bpy_prop_array" or isinstance(prop, (Vector, Euler, Quaternion)):
            # rna arrays (ex. FloatVectorProperty) must be converted to plain lists, otherwise the property
            # wrapper itself ends up in the data, which compares by identity instead of by value
            return [prop_to_json(value) for value in prop]
        elif isinstance(prop, Matrix):
            return [[value for value in row] for row in prop]
        elif hasattr(prop, "to_dict"):
            return prop.to_dict()
        else:
            return prop

    data = {}
    for prop in iter_prop(prop_group):
        if prop in blacklist or (whitelist and prop not in whitelist):
            continue
        value = prop_to_json(getattr(prop_group, prop))
        if value is not None:
            data[prop] = value
    return data


def json_to_prop_group(prop_group, data: dict, blacklist: list[str] = None, whitelist: list[str] = None):
    blacklist = ["rna_type", "name"] + (blacklist or [])
    for prop in iter_prop(prop_group):
        if prop in blacklist or (whitelist and prop not in whitelist):
            continue
        default = getattr(prop_group, prop)
        if isinstance(default, list) or type(default).__name__ == "bpy_prop_collection_idprop":
            if prop in data:
                default.clear()
            for element in data.get(prop, default):
                default.add()
                if hasattr(default[-1], "from_dict"):
                    default[-1].from_dict(element)
                else:
                    json_to_prop_group(default[-1], element, blacklist, whitelist)
        elif hasattr(default, "from_dict"):
            default.from_dict(data.get(prop, {}))
        else:
            setattr(prop_group, prop, data.get(prop, default))


def fix_invalid_props(prop_group):
    """Fixes simple invalid values like deprecated enums and values that are out of range."""
    for prop_attr in iter_prop(prop_group):
        if prop_attr in {"rna_type", "name"}:
            continue
        prop_value = getattr(prop_group, prop_attr)
        prop_def: bpy.types.Property = prop_group.bl_rna.properties[prop_attr]
        if prop_def.type == "COLLECTION":
            for element in prop_value:
                fix_invalid_props(element)
        elif prop_def.type == "POINTER" and isinstance(prop_value, bpy.types.PropertyGroup):
            fix_invalid_props(prop_value)
        elif prop_def.type == "ENUM":
            if prop_value not in [enum.identifier for enum in prop_def.enum_items]:
                prop_group[prop_attr] = prop_def.default
        elif prop_value is not None:  # Sets this again, ensures ints, floats and colors are within their range
            prop_group[prop_attr] = prop_value


T = TypeVar("T")
SetOrVal = T | list[T]


def get_first_set_prop(old_loc, old_props: SetOrVal[str]):
    """Pops all old props and returns the first one that is set"""

    def as_set(val: SetOrVal[T]) -> set[T]:
        if isinstance(val, Iterable) and not isinstance(val, str):
            return set(val)
        else:
            return {val}

    result = None
    for old_prop in as_set(old_props):
        old_value = old_loc.pop(old_prop, None)
        if old_value is not None:
            result = old_value
    return result


def upgrade_old_prop(
    new_loc,
    new_prop: str,
    old_loc,
    old_props: SetOrVal[str],
    old_enum: list[str] = None,
    fix_forced_base_16=False,
):
    try:
        new_prop_def = new_loc.bl_rna.properties[new_prop]
        new_prop_value = getattr(new_loc, new_prop)
        assert not old_enum or new_prop_def.type == "ENUM"
        assert not (old_enum and fix_forced_base_16)

        old_value = get_first_set_prop(old_loc, old_props)
        if old_value is None:
            return False

        if new_prop_def.type == "ENUM":
            if isinstance(old_value, str):
                new_enum_options = {enum_item.identifier for enum_item in new_prop_def.enum_items}
                if old_value not in new_enum_options:
                    return False
            elif not isinstance(old_value, int):
                raise ValueError(f"({old_value}) not an int, but {new_prop} is an enum")
            elif old_enum:
                if old_value >= len(old_enum):
                    raise ValueError(f"({old_value}) not in {old_enum}")
                old_value = old_enum[old_value]
            else:
                if old_value >= len(new_prop_def.enum_items):
                    raise ValueError(f"({old_value}) not in {new_prop}´s enum items")
                old_value = new_prop_def.enum_items[old_value].identifier
        elif isinstance(new_prop_value, bpy.types.PropertyGroup):
            recursiveCopyOldPropertyGroup(old_value, new_prop_value)
            print(f"Upgraded {new_prop} from old location {old_loc} with props {old_props} via recursive group copy")
            return True
        elif isinstance(new_prop_value, bpy.types.Collection):
            copyPropertyCollection(old_value, new_prop_value)
            print(f"Upgraded {new_prop} from old location {old_loc} with props {old_props} via collection copy")
            return True
        elif fix_forced_base_16:
            try:
                if not isinstance(old_value, str):
                    raise ValueError(f"({old_value}) not a string")
                old_value = int(old_value, 16)
                if new_prop_def.type == "STRING":
                    old_value = intToHex(old_value)
            except ValueError as exc:
                raise ValueError(f"({old_value}) not a valid base 16 integer") from exc

        if new_prop_def.type == "STRING":
            old_value = str(old_value)
        if getattr(new_loc, new_prop, None) == old_value:
            return False
        setattr(new_loc, new_prop, old_value)
        print(f'{new_prop} set to "{getattr(new_loc, new_prop)}"')
        return True
    except Exception as exc:
        print(f"Failed to upgrade {new_prop} from old location {old_loc} with props {old_props}")
        traceback.print_exc()
        return False


WORLD_WARNING_COUNT = 0


def create_or_get_world(scene: Scene) -> World:
    """
    Given a scene, this function will return:
    - The world selected in the scene if the scene has a selected world.
    - The first world in bpy.data.worlds if the current file has a world. (Which it almost always does because of the f3d nodes library)
    - Create a world named "Fast64" and return it if no world exits.
    This function does not assign any world to the scene.
    """
    global WORLD_WARNING_COUNT
    if scene.world:
        WORLD_WARNING_COUNT = 0
        return scene.world
    elif bpy.data.worlds:
        world: World = bpy.data.worlds.values()[0]
        if WORLD_WARNING_COUNT < 10:
            print(f'No world selected in scene, selected the first one found in this file "{world.name}".')
            WORLD_WARNING_COUNT += 1
        return world
    else:  # Almost never reached because the node library has its own world
        WORLD_WARNING_COUNT = 0
        print(f'No world in this file, creating world named "Fast64".')
        return bpy.data.worlds.new("Fast64")


def set_if_different(owner: object, prop: str, value):
    if getattr(owner, prop) != value:
        setattr(owner, prop, value)


def set_prop_if_in_data(owner: object, prop_name: str, data: dict, data_name: str):
    if data_name in data:
        set_if_different(owner, prop_name, data[data_name])


def wrap_func_with_error_message(error_message: Callable):
    """Decorator for big, reused functions that need generic info in errors, such as material exports."""

    def decorator(func):
        def wrapper(*args, **kwargs):
            # Get the argument names and values (positional and keyword)
            sig = inspect.signature(func)
            bound_args = sig.bind(*args, **kwargs)
            bound_args.apply_defaults()
            try:
                return func(*args, **kwargs)
            except Exception as exc:
                raise PluginError(f"{error_message(bound_args.arguments)} {exc}") from exc

        return wrapper

    return decorator


def as_posix(path: Path) -> str:
    if isinstance(path, Path):
        path = path.as_posix()
    return path.replace("\\", "/")  # Windows path sometimes still has backslashes?
