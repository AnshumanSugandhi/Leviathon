"""AI script and scene storyboard generator for Leviathon (delegates to Layer 1 `layers.story`)."""
from .layers.story import STORYBOARD_SCHEMA as SCENE_SCHEMA, generate_hooks, generate_storyboard, tidy_script


def generate_script(topic: str, duration=None, scenes=None, lang: str = "en",
                    aspect: str = "9:16", chosen_hook: str = "", visual_style: str = "3d_animation"):
    return generate_storyboard(
        topic,
        duration=duration,
        scenes=scenes,
        lang=lang,
        aspect=aspect,
        chosen_hook=chosen_hook,
        visual_style=visual_style,
    )


__all__ = ["SCENE_SCHEMA", "generate_hooks", "generate_script", "generate_storyboard", "tidy_script"]
