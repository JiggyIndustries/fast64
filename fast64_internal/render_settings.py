import bpy
import mathutils
from .utility import *


def update_scene_props_from_rs_enableFogPreview(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["FogEnable"].default_value = int(renderSettings.enableFogPreview)


def update_scene_props_from_rs_fogPreviewColor(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["FogColor"].default_value = s_rgb_alpha_1_tuple(renderSettings.fogPreviewColor)


def update_scene_props_from_rs_clippingPlanes(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["F3D_NearClip"].default_value = float(renderSettings.clippingPlanes[0])
    sceneOutputs.inputs["F3D_FarClip"].default_value = float(renderSettings.clippingPlanes[1])


def update_scene_props_from_rs_fogPreviewPosition(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["FogNear"].default_value = renderSettings.fogPreviewPosition[0]
    sceneOutputs.inputs["FogFar"].default_value = renderSettings.fogPreviewPosition[1]


def update_scene_props_from_rs_ambientColor(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["AmbientColor"].default_value = s_rgb_alpha_1_tuple(renderSettings.ambientColor)


def update_scene_props_from_rs_light0Color(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light0Color"].default_value = s_rgb_alpha_1_tuple(renderSettings.light0Color)


def update_scene_props_from_rs_light0Direction(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light0Dir"].default_value = renderSettings.light0Direction


def update_scene_props_from_rs_light0SpecSize(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light0Size"].default_value = renderSettings.light0SpecSize


def update_scene_props_from_rs_light1Color(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light1Color"].default_value = s_rgb_alpha_1_tuple(renderSettings.light1Color)


def update_scene_props_from_rs_light1Direction(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light1Dir"].default_value = renderSettings.light1Direction


def update_scene_props_from_rs_light1SpecSize(
    sceneOutputs: bpy.types.NodeGroupOutput, renderSettings: "Fast64RenderSettings_Properties"
):
    sceneOutputs.inputs["Light1Size"].default_value = renderSettings.light1SpecSize


def update_scene_props_from_rs_useWorldSpaceLighting(renderSettings: "Fast64RenderSettings_Properties"):
    bpy.data.node_groups["GetSpecularNormal"].nodes["GeometryNormal"].node_tree = bpy.data.node_groups[
        "GeometryNormal_WorldSpace" if renderSettings.useWorldSpaceLighting else "GeometryNormal_ViewSpace"
    ]


def update_scene_props_from_render_settings(
    sceneOutputs: bpy.types.NodeGroupOutput,
    renderSettings: "Fast64RenderSettings_Properties",
):
    update_scene_props_from_rs_enableFogPreview(sceneOutputs, renderSettings)
    update_scene_props_from_rs_fogPreviewColor(sceneOutputs, renderSettings)
    update_scene_props_from_rs_clippingPlanes(sceneOutputs, renderSettings)
    update_scene_props_from_rs_fogPreviewPosition(sceneOutputs, renderSettings)
    update_scene_props_from_rs_ambientColor(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light0Color(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light0Direction(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light0SpecSize(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light1Color(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light1Direction(sceneOutputs, renderSettings)
    update_scene_props_from_rs_light1SpecSize(sceneOutputs, renderSettings)
    update_scene_props_from_rs_useWorldSpaceLighting(renderSettings)

    # TODO use a callback on the scale props to set this value
    sceneOutputs.inputs["Blender_Game_Scale"].default_value = float(get_blender_to_game_scale(bpy.context))


def getGroupOutputNode(nodeTree):
    # Translation > New Data names a new node in the UI language, so "Group Output" isn't there to look up
    for node in nodeTree.nodes:
        if node.type == "GROUP_OUTPUT":
            return node
    return None


def getSceneOutputs():
    sceneProps = bpy.data.node_groups.get("SceneProperties")
    if sceneProps == None:
        print("Could not locate SceneProperties!")
        return None

    sceneOutputs: bpy.types.NodeGroupOutput = getGroupOutputNode(sceneProps)
    if sceneOutputs is None:
        print("SceneProperties has no group output!")
        return None

    return sceneOutputs


class ManualUpdatePreviewOperator(bpy.types.Operator):
    bl_idname = "view3d.fast64_manual_update_preview"
    bl_label = "Update Preview"
    bl_description = "Apply the F3D Render Settings to the view"

    def execute(self, context):
        sceneOutputs = getSceneOutputs()
        renderSettings = bpy.context.scene.fast64.renderSettings

        if sceneOutputs is None:
            return {"CANCELLED"}

        update_scene_props_from_render_settings(sceneOutputs, renderSettings)
        return {"FINISHED"}


def make_callback(update_scene_props_from_rs_func):
    def on_update_rs_func(self: "Fast64RenderSettings_Properties", context):
        if not self.enableAutoUpdatePreview:
            return
        sceneOutputs = getSceneOutputs()
        if sceneOutputs is not None:
            update_scene_props_from_rs_func(sceneOutputs, self)

    return on_update_rs_func


# These are all the callbacks that modify values in the scene properties node group
# Since modifying node values turns out to be very slow,
# we need one callback per prop in order to update the specific associated value.
on_update_rs_enableFogPreview = make_callback(update_scene_props_from_rs_enableFogPreview)
on_update_rs_fogPreviewColor = make_callback(update_scene_props_from_rs_fogPreviewColor)
on_update_rs_clippingPlanes = make_callback(update_scene_props_from_rs_clippingPlanes)
on_update_rs_fogPreviewPosition = make_callback(update_scene_props_from_rs_fogPreviewPosition)
on_update_rs_ambientColor = make_callback(update_scene_props_from_rs_ambientColor)
on_update_rs_light0Color = make_callback(update_scene_props_from_rs_light0Color)
on_update_rs_light0Direction = make_callback(update_scene_props_from_rs_light0Direction)
on_update_rs_light0SpecSize = make_callback(update_scene_props_from_rs_light0SpecSize)
on_update_rs_light1Color = make_callback(update_scene_props_from_rs_light1Color)
on_update_rs_light1Direction = make_callback(update_scene_props_from_rs_light1Direction)
on_update_rs_light1SpecSize = make_callback(update_scene_props_from_rs_light1SpecSize)
on_update_rs_useWorldSpaceLighting = make_callback(update_scene_props_from_rs_useWorldSpaceLighting)

del make_callback


def on_update_render_settings(self, context: bpy.types.Context):
    sceneProps = bpy.data.node_groups.get("SceneProperties")
    if sceneProps == None:
        print("Could not locate sceneProps!")
        return

    sceneOutputs = getSceneOutputs()
    if sceneOutputs is not None:
        # not self: scale properties share this callback, and self is then
        # their owner rather than the render settings
        update_scene_props_from_render_settings(sceneOutputs, context.scene.fast64.renderSettings)


def resync_scene_props():
    if "GetSpecularNormal" in bpy.data.node_groups:
        # Lighting space needs to be updated due to the nodes being shared and reloaded
        update_scene_props_from_rs_useWorldSpaceLighting(bpy.context.scene.fast64.renderSettings)


def on_update_render_settings_enableAutoUpdatePreview(self, context):
    # Update on enabling but not disabling
    if self.enableAutoUpdatePreview:
        on_update_render_settings(self, context)


class Fast64RenderSettings_Properties(bpy.types.PropertyGroup):
    enableAutoUpdatePreview: bpy.props.BoolProperty(
        name="Auto Update Preview",
        description="If enabled, the view will update automatically when changing render settings",
        default=True,
        update=on_update_render_settings_enableAutoUpdatePreview,
    )
    enableFogPreview: bpy.props.BoolProperty(
        name="Enable Fog Preview",
        default=True,
        update=on_update_render_settings,
    )
    fogPreviewColor: bpy.props.FloatVectorProperty(
        name="Fog Color",
        subtype="COLOR",
        size=4,
        min=0,
        max=1,
        default=(1, 1, 1, 1),
        update=on_update_rs_fogPreviewColor,
    )
    ambientColor: bpy.props.FloatVectorProperty(
        name="Ambient Light",
        subtype="COLOR",
        size=4,
        min=0,
        max=1,
        default=(0.5, 0.5, 0.5, 1),
        update=on_update_rs_ambientColor,
    )
    light0Color: bpy.props.FloatVectorProperty(
        name="Light 0 Color",
        subtype="COLOR",
        size=4,
        min=0,
        max=1,
        default=(1, 1, 1, 1),
        update=on_update_rs_light0Color,
    )
    light0Direction: bpy.props.FloatVectorProperty(
        name="Light 0 Direction",
        subtype="DIRECTION",
        size=3,
        min=-1,
        max=1,
        default=mathutils.Vector((1.0, -1.0, 1.0)).normalized(),  # pre normalized
        update=on_update_rs_light0Direction,
    )
    light0SpecSize: bpy.props.IntProperty(
        name="Light 0 Specular Size",
        min=1,
        max=255,
        default=3,
        update=on_update_rs_light0SpecSize,
    )
    light1Color: bpy.props.FloatVectorProperty(
        name="Light 1 Color",
        subtype="COLOR",
        size=4,
        min=0,
        max=1,
        default=(0, 0, 0, 1),
        update=on_update_rs_light1Color,
    )
    light1Direction: bpy.props.FloatVectorProperty(
        name="Light 1 Direction",
        subtype="DIRECTION",
        size=3,
        min=-1,
        max=1,
        default=mathutils.Vector((-1.0, 1.0, -1.0)).normalized(),  # pre normalized
        update=on_update_rs_light1Direction,
    )
    light1SpecSize: bpy.props.IntProperty(
        name="Light 1 Specular Size",
        min=1,
        max=255,
        default=3,
        update=on_update_rs_light1SpecSize,
    )
    useWorldSpaceLighting: bpy.props.BoolProperty(
        name="Use World Space Lighting",
        default=True,
        update=on_update_render_settings,
    )
    # Fog Preview is int because values reflect F3D values
    fogPreviewPosition: bpy.props.IntVectorProperty(
        name="Fog Position",
        size=2,
        min=0,
        max=1000,
        default=(985, 1000),
        update=on_update_rs_fogPreviewPosition,
    )
    # Clipping planes are float because values reflect F3D values
    clippingPlanes: bpy.props.FloatVectorProperty(
        name="Clipping Planes",
        size=2,
        min=0,
        default=(100, 30000),
        update=on_update_rs_clippingPlanes,
    )
