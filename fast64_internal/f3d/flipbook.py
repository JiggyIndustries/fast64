import bpy
from bpy.utils import register_class, unregister_class
from .f3d_gbi import FImage
from .f3d_material import iter_tex_nodes
from ..utility import prop_split, CollectionProperty
from dataclasses import dataclass
import dataclasses


@dataclass
class TextureFlipbook:
    name: str
    exportMode: str
    textureNames: list[str]
    images: list[tuple[bpy.types.Image, FImage]] = dataclasses.field(default_factory=list)


class FlipbookImagePointerProperty(bpy.types.PropertyGroup):
    image: bpy.props.PointerProperty(type=bpy.types.Image)
    name: bpy.props.StringProperty(name="Name", default="gImage")


def drawTextureArray(layout: bpy.types.UILayout, textureArray: CollectionProperty, index: int, exportMode: str):
    for i in range(len(textureArray)):
        drawTextureArrayProperty(layout, textureArray[i], i, index, exportMode)

    addOp = layout.operator(AddFlipbookTexture.bl_idname, text="Add Texture")
    addOp.combinerTexIndex = index
    addOp.arrayIndex = len(textureArray)


def drawTextureArrayProperty(
    layout: bpy.types.UILayout,
    texturePointer: FlipbookImagePointerProperty,
    arrayIndex: int,
    texNum: int,
    exportMode: str,
):
    col = layout.column()

    box = col.box().column()
    if exportMode == "Individual":
        prop_split(box, texturePointer, "name", "Texture Name")

    box.template_ID(texturePointer, "image", new="image.new", open="image.open")

    row = box.row()
    buttons = row.row(align=True)
    visualizeOp = buttons.operator(VisualizeFlipbookTexture.bl_idname, text="Visualize", icon="VIEW_CAMERA")
    visualizeOp.arrayIndex = arrayIndex
    visualizeOp.combinerTexIndex = texNum

    addOp = buttons.operator(AddFlipbookTexture.bl_idname, text="", icon="ADD")
    addOp.arrayIndex = arrayIndex + 1
    addOp.combinerTexIndex = texNum

    removeOp = buttons.operator(RemoveFlipbookTexture.bl_idname, text="", icon="REMOVE")
    removeOp.arrayIndex = arrayIndex
    removeOp.combinerTexIndex = texNum

    moveUp = buttons.operator(MoveFlipbookTexture.bl_idname, text="", icon="TRIA_UP")
    moveUp.arrayIndex = arrayIndex
    moveUp.offset = -1
    moveUp.combinerTexIndex = texNum

    moveDown = buttons.operator(MoveFlipbookTexture.bl_idname, text="", icon="TRIA_DOWN")
    moveDown.arrayIndex = arrayIndex
    moveDown.offset = 1
    moveUp.combinerTexIndex = texNum


class AddFlipbookTexture(bpy.types.Operator):
    bl_idname = "material.add_flipbook_texture"
    bl_label = "Add Flipbook Texture"
    bl_options = {"REGISTER", "UNDO"}
    arrayIndex: bpy.props.IntProperty()
    combinerTexIndex: bpy.props.IntProperty()

    def execute(self, context):
        material = context.material
        flipbook = getattr(material.flipbookGroup, "flipbook" + str(self.combinerTexIndex))
        flipbook.textures.add()
        flipbook.textures.move(len(flipbook.textures) - 1, self.arrayIndex)
        self.report({"INFO"}, "Success!")
        return {"FINISHED"}


class RemoveFlipbookTexture(bpy.types.Operator):
    bl_idname = "material.remove_flipbook_texture"
    bl_label = "Remove Flipbook Texture"
    bl_options = {"REGISTER", "UNDO"}
    arrayIndex: bpy.props.IntProperty()
    combinerTexIndex: bpy.props.IntProperty()

    def execute(self, context):
        material = context.material
        flipbook = getattr(material.flipbookGroup, "flipbook" + str(self.combinerTexIndex))
        flipbook.textures.remove(self.arrayIndex)
        self.report({"INFO"}, "Success!")
        return {"FINISHED"}


class MoveFlipbookTexture(bpy.types.Operator):
    bl_idname = "material.move_flipbook_texture"
    bl_label = "Move Flipbook Texture"
    bl_options = {"REGISTER", "UNDO"}
    combinerTexIndex: bpy.props.IntProperty()
    arrayIndex: bpy.props.IntProperty()
    offset: bpy.props.IntProperty()

    def execute(self, context):
        material = context.material
        flipbook = getattr(material.flipbookGroup, "flipbook" + str(self.combinerTexIndex))
        flipbook.textures.move(self.arrayIndex, self.arrayIndex + self.offset)
        self.report({"INFO"}, "Success!")
        return {"FINISHED"}


class VisualizeFlipbookTexture(bpy.types.Operator):
    bl_idname = "material.visualize_flipbook_texture"
    bl_label = "Visualize Flipbook Texture"
    bl_options = {"REGISTER", "UNDO"}
    combinerTexIndex: bpy.props.IntProperty()
    arrayIndex: bpy.props.IntProperty()

    def execute(self, context):
        material = context.material
        flipbook = getattr(material.flipbookGroup, "flipbook" + str(self.combinerTexIndex))
        texProp = getattr(material.f3d_mat, "tex" + str(self.combinerTexIndex))

        setTexNodeImage(context.material, self.combinerTexIndex, self.arrayIndex)

        self.report({"INFO"}, "Success!")
        return {"FINISHED"}


enumFlipbookExportMode = [
    ("Array", "Array", "Array"),
    ("Individual", "Individual", "Individual"),
]


class FlipbookProperty(bpy.types.PropertyGroup):
    enable: bpy.props.BoolProperty()
    name: bpy.props.StringProperty(default="sFlipbookTextures")
    exportMode: bpy.props.EnumProperty(default="Array", items=enumFlipbookExportMode)
    textures: bpy.props.CollectionProperty(type=FlipbookImagePointerProperty)


class FlipbookGroupProperty(bpy.types.PropertyGroup):
    flipbook0: bpy.props.PointerProperty(type=FlipbookProperty)
    flipbook1: bpy.props.PointerProperty(type=FlipbookProperty)


def setTexNodeImage(material: bpy.types.Material, texIndex: int, flipbookIndex: int):
    flipbook = getattr(material.flipbookGroup, "flipbook" + str(texIndex))
    for texNode in iter_tex_nodes(material.node_tree, texIndex):
        if texNode.image is not flipbook.textures[flipbookIndex].image:
            texNode.image = flipbook.textures[flipbookIndex].image


flipbook_classes = [
    FlipbookImagePointerProperty,
    AddFlipbookTexture,
    RemoveFlipbookTexture,
    MoveFlipbookTexture,
    VisualizeFlipbookTexture,
    FlipbookProperty,
    FlipbookGroupProperty,
]


def flipbook_register():
    for cls in flipbook_classes:
        register_class(cls)

    bpy.types.Material.flipbookGroup = bpy.props.PointerProperty(type=FlipbookGroupProperty)


def flipbook_unregister():
    for cls in reversed(flipbook_classes):
        unregister_class(cls)

    del bpy.types.Material.flipbookGroup
