from .prompt_generator_node import PackPromptGeneratorNode

NODE_CLASS_MAPPINGS = {
    "PackPromptGeneratorLite": PackPromptGeneratorNode,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "PackPromptGeneratorLite": "Gerador de prompt de pack (Lite)"
}

__all__ = ['NODE_CLASS_MAPPINGS', 'NODE_DISPLAY_NAME_MAPPINGS']

print("------------------------------------------")
print("PackCREATOR_BOLADEX Lite Nodes LOADED")
print("------------------------------------------")
