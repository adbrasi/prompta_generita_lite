import random
import re
import time
import logging
from typing import List, Dict, Optional
from dataclasses import dataclass
from pathlib import Path

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)


@dataclass
class OutfitDistribution:
    outfit: str
    weight: float = 1.0


class PromptFileCache:
    """Caches file contents keyed by path, invalidates on mtime change."""

    def __init__(self):
        self._cache: Dict[str, List[str]] = {}
        self._file_mtimes: Dict[str, float] = {}

    def get_lines(self, filepath: str) -> List[str]:
        path = Path(filepath)
        if not path.exists():
            logger.warning(f"File not found: {filepath}")
            return []

        current_mtime = path.stat().st_mtime
        if (filepath not in self._cache
                or self._file_mtimes.get(filepath) != current_mtime):
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    lines = [line.strip() for line in f if line.strip()]
                self._cache[filepath] = lines
                self._file_mtimes[filepath] = current_mtime
                logger.info(f"Loaded {len(lines)} lines from {filepath}")
            except Exception as e:
                logger.error(f"Error reading file {filepath}: {e}")
                return []

        return self._cache[filepath]


class OutfitParser:
    """Parses outfit strings with /cut separators and distributes them."""

    SEPARATOR_PATTERN = re.compile(r'/cut', re.IGNORECASE)

    @classmethod
    def parse_outfits(cls, outfit_string: str) -> List[OutfitDistribution]:
        if not outfit_string or not outfit_string.strip():
            return [OutfitDistribution("")]

        parts = cls.SEPARATOR_PATTERN.split(outfit_string)
        parts = [part.strip() for part in parts if part.strip()]
        if not parts:
            return [OutfitDistribution("")]
        return [OutfitDistribution(outfit) for outfit in parts]

    @classmethod
    def distribute_outfits(cls, outfits: List[OutfitDistribution], count: int, rng: random.Random) -> List[str]:
        if not outfits or count <= 0:
            return []

        total_weight = sum(o.weight for o in outfits)
        distributions: List[str] = []
        remaining = count
        for i, outfit in enumerate(outfits):
            if i == len(outfits) - 1:
                outfit_count = remaining
            else:
                outfit_count = int((outfit.weight / total_weight) * count)
                remaining -= outfit_count
            distributions.extend([outfit.outfit] * outfit_count)

        rng.shuffle(distributions)
        return distributions


class PromptCleaner:
    """Cleans comma formatting and removes duplicate/empty tags."""

    @staticmethod
    def cleanup_tags(text: str) -> str:
        if not text:
            return ""
        text = re.sub(r'\s*,\s*(?:,\s*)+', ', ', text)
        text = re.sub(r'^[,\s]+|[,\s]+$', '', text)

        tags: List[str] = []
        for tag in text.split(','):
            tag = tag.strip()
            if tag and tag not in tags:
                tags.append(tag)
        return ', '.join(tags)


class EnhancedRandomGenerator:
    """Isolated RNG instance; accepts seed or falls back to time-based entropy."""

    def __init__(self, seed: Optional[int] = None):
        if seed is None or seed < 0:
            actual_seed = int(time.time() * 1000000) % (2**32)
            self.rng = random.Random(actual_seed)
            self.seed = None
        else:
            self.rng = random.Random(seed)
            self.seed = seed

    def sample_unique(self, population: List, k: int) -> List:
        if not population:
            return []
        k = min(k, len(population))
        if k <= 0:
            return []
        return self.rng.sample(list(population), k)


class PackPromptGeneratorCore:
    """Generates prompts from manual character description + per-section outfits."""

    def __init__(self, base_path: str):
        self.base_path = Path(base_path)
        self.sections_path = self.base_path / "sections"
        self.file_cache = PromptFileCache()

    def _select_section_prompts(self,
                                filename: str,
                                count: int,
                                pingpong: bool,
                                rng: EnhancedRandomGenerator) -> List[str]:
        if count <= 0:
            return []
        path = self.sections_path / filename
        lines = self.file_cache.get_lines(str(path))
        if not lines:
            return []

        if not pingpong:
            if count > len(lines):
                logger.warning(
                    "Pedido de %d prompts em %s mas só há %d linhas únicas; "
                    "retornando %d sem repetição.",
                    count, filename, len(lines), len(lines),
                )
            return rng.sample_unique(lines, min(count, len(lines)))

        if filename.lower().endswith("v2.txt"):
            counterpart = filename[:-6] + ".txt"
        else:
            counterpart = filename[:-4] + "V2.txt"
        counterpart_path = self.sections_path / counterpart
        lines_b = self.file_cache.get_lines(str(counterpart_path)) if counterpart_path.exists() else []
        if not lines_b:
            return rng.sample_unique(lines, min(count, len(lines)))

        chosen: List[str] = []
        for i in range(count):
            source = lines if i % 2 == 0 else lines_b
            chosen.append(rng.rng.choice(source))
        return chosen

    @staticmethod
    def _build_prompt(character_description: str, outfit: str, section_prompt: str) -> str:
        parts = []
        if character_description.strip():
            parts.append(character_description.strip())
        if outfit.strip():
            parts.append(outfit.strip())
        if section_prompt.strip():
            parts.append(section_prompt.strip())
        return PromptCleaner.cleanup_tags(", ".join(parts))

    @staticmethod
    def _parse_backgrounds(text: str) -> List[str]:
        if not text or not text.strip():
            return []
        parts = re.split(r"/cut|/|\n", text.strip(), flags=re.IGNORECASE)
        seen = set()
        result = []
        for part in parts:
            cleaned = part.strip()
            key = re.sub(r"\s+", " ", cleaned.lower())
            if cleaned and key not in seen:
                seen.add(key)
                result.append(cleaned)
        return result

    @staticmethod
    def _distribute_backgrounds(backgrounds: List[str], total: int) -> List[str]:
        if not backgrounds or total <= 0:
            return []
        if total <= len(backgrounds):
            return backgrounds[:total]
        base = total // len(backgrounds)
        rem = total % len(backgrounds)
        counts = [base] * len(backgrounds)
        if rem:
            counts[-1] += rem
        assignments: List[str] = []
        for bg, cnt in zip(backgrounds, counts):
            if cnt > 0:
                assignments.extend([bg] * cnt)
        return assignments[:total]

    def gerar_prompts(self,
                      character_description: str,
                      s1_source: str,
                      s2_source: str,
                      s3_source: str,
                      s1_outfit: str,
                      s2_outfit: str,
                      s3_outfit: str,
                      s1_prompt_count: int,
                      s2_prompt_count: int,
                      s3_prompt_count: int,
                      background: str,
                      pingpong: bool,
                      seed: Optional[int] = None) -> List[str]:
        rng = EnhancedRandomGenerator(seed)

        sections = [
            ("s1", s1_source, s1_outfit, s1_prompt_count),
            ("s2", s2_source, s2_outfit, s2_prompt_count),
            ("s3", s3_source, s3_outfit, s3_prompt_count),
        ]

        prompts: List[str] = []
        for _, source, outfit_string, prompt_count in sections:
            section_prompts = self._select_section_prompts(source, prompt_count, pingpong, rng)
            if not section_prompts:
                continue

            outfits = OutfitParser.parse_outfits(outfit_string)
            outfits_assigned = OutfitParser.distribute_outfits(
                outfits, len(section_prompts), rng.rng
            )
            if not outfits_assigned:
                outfits_assigned = [""] * len(section_prompts)

            for prompt_line, outfit in zip(section_prompts, outfits_assigned):
                combined = self._build_prompt(character_description, outfit, prompt_line)
                if combined:
                    prompts.append(combined)

        backgrounds = self._parse_backgrounds(background)
        if backgrounds and prompts:
            assignments = self._distribute_backgrounds(backgrounds, len(prompts))
            if assignments:
                rng.rng.shuffle(assignments)
                prompts = [
                    PromptCleaner.cleanup_tags(f"{prompt}, {bg}")
                    for prompt, bg in zip(prompts, assignments)
                ]

        return prompts


class PackPromptGeneratorNode:
    """ComfyUI node: manual character/outfit prompt pack generator."""

    def __init__(self):
        self.base_dir = Path(__file__).parent
        self.generator = PackPromptGeneratorCore(str(self.base_dir))

    @classmethod
    def _list_section_files(cls) -> List[str]:
        sections_dir = Path(__file__).parent / "sections"
        if sections_dir.exists():
            files = sorted(p.name for p in sections_dir.glob("*.txt"))
        else:
            files = []
        return files or ["section1.txt"]

    @classmethod
    def INPUT_TYPES(cls):
        section_files = cls._list_section_files()
        default_s1 = "section1.txt" if "section1.txt" in section_files else section_files[0]
        default_s2 = "section2.txt" if "section2.txt" in section_files else section_files[0]
        default_s3 = "section3.txt" if "section3.txt" in section_files else section_files[0]

        return {
            "required": {
                "character_description": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Descreva o personagem (tags, trigger words, etc.)"
                }),
                "s1_source": (section_files, {"default": default_s1}),
                "s2_source": (section_files, {"default": default_s2}),
                "s3_source": (section_files, {"default": default_s3}),
                "s1_outfit": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Outfits da seção 1 separados por /cut"
                }),
                "s2_outfit": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Outfits da seção 2 separados por /cut"
                }),
                "s3_outfit": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Outfits da seção 3 separados por /cut"
                }),
                "s1_prompt_count": ("INT", {"default": 1, "min": 0, "max": 100, "step": 1}),
                "s2_prompt_count": ("INT", {"default": 1, "min": 0, "max": 100, "step": 1}),
                "s3_prompt_count": ("INT", {"default": 1, "min": 0, "max": 100, "step": 1}),
                "background": ("STRING", {
                    "multiline": True,
                    "default": "",
                    "placeholder": "Backgrounds separados por / ou /cut"
                }),
                "pingpong": ("BOOLEAN", {"default": False}),
                "seed": ("INT", {"default": -1, "min": -1, "max": 0xffffffffffffffff}),
            },
        }

    RETURN_TYPES = ("STRING",)
    RETURN_NAMES = ("generated_prompts",)
    OUTPUT_IS_LIST = (True,)
    FUNCTION = "gerar"
    CATEGORY = "Prompt Utilities/Packreator"

    @classmethod
    def IS_CHANGED(cls, **kwargs):
        return float("nan")

    def gerar(self,
              character_description,
              s1_source,
              s2_source,
              s3_source,
              s1_outfit,
              s2_outfit,
              s3_outfit,
              s1_prompt_count,
              s2_prompt_count,
              s3_prompt_count,
              background,
              pingpong,
              seed=-1):
        actual_seed = None if seed == -1 else seed
        try:
            prompts = self.generator.gerar_prompts(
                character_description=character_description,
                s1_source=s1_source,
                s2_source=s2_source,
                s3_source=s3_source,
                s1_outfit=s1_outfit,
                s2_outfit=s2_outfit,
                s3_outfit=s3_outfit,
                s1_prompt_count=s1_prompt_count,
                s2_prompt_count=s2_prompt_count,
                s3_prompt_count=s3_prompt_count,
                background=background,
                pingpong=pingpong,
                seed=actual_seed,
            )
            return (prompts,)
        except Exception as e:
            logger.error(f"Erro no Gerador de prompt de pack (Lite): {e}")
            return ([],)
