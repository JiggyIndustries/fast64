import bpy
from bpy.utils import register_class, unregister_class

from .utility import attemptModifierApply, raisePluginError, PluginError


class ArmatureApplyWithMeshOperator(bpy.types.Operator):
    # set bl_ properties
    bl_description = (
        "Applies current pose as default pose. Useful for " + "rigging an armature that is not in T/A pose."
    )
    bl_idname = "object.armature_apply_w_mesh"
    bl_label = "Apply As Rest Pose"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    # Called on demand (i.e. button press, menu item)
    # Can also be called from operator search menu (Spacebar)
    def execute(self, context):
        try:
            if context.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")

            if len(context.selected_objects) == 0:
                raise PluginError("Armature not selected.")
            elif type(context.selected_objects[0].data) is not bpy.types.Armature:
                raise PluginError("Armature not selected.")

            armatureObj = context.selected_objects[0]
            armatureApplyWithMesh(armatureObj, context)
        except Exception as e:
            if context.mode != "OBJECT":
                bpy.ops.object.mode_set(mode="OBJECT")
            raisePluginError(self, e)
            return {"CANCELLED"}

        self.report({"INFO"}, "Applied armature with mesh.")
        return {"FINISHED"}  # must return a set


def armatureApplyWithMesh(armatureObj: bpy.types.Object, context: bpy.types.Context):
    from .utility import selectSingleObject

    for child in armatureObj.children:
        if child.type != "MESH":
            continue
        armatureModifier = None
        for modifier in child.modifiers:
            if isinstance(modifier, bpy.types.ArmatureModifier):
                armatureModifier = modifier
        if armatureModifier is None:
            continue

        selectSingleObject(child)
        bpy.ops.object.modifier_copy(modifier=armatureModifier.name)
        print(len(child.modifiers))
        attemptModifierApply(armatureModifier)

    selectSingleObject(armatureObj)
    bpy.ops.object.mode_set(mode="POSE")
    bpy.ops.pose.armature_apply()
    if context.mode != "OBJECT":
        bpy.ops.object.mode_set(mode="OBJECT")


classes = (ArmatureApplyWithMeshOperator,)


def utility_anim_register():
    for cls in classes:
        register_class(cls)


# called on add-on disabling
def utility_anim_unregister():
    for cls in classes:
        unregister_class(cls)
