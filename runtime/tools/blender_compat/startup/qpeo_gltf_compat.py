"""Debian Blender 3.4 glTF importer uses the removed NumPy bool alias."""

def register():
    import bpy
    if bpy.app.version[:2] != (3, 4):
        return
    import numpy as np
    # np.bool was the Python builtin bool. Only restore the missing name
    # inside this Blender process. Leave existing NumPy types untouched.
    if "bool" not in vars(np):
        np.bool = bool


def unregister():
    pass


if __name__ == "__main__":
    register()
