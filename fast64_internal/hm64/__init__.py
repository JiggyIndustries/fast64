# Banjo-Kazooie, and Banjo-Tooie once it's added


def hm64_register():
    from .bk64 import register as register_bk64

    register_bk64()


def hm64_unregister():
    from .bk64 import unregister as unregister_bk64

    unregister_bk64()
