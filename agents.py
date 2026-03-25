from __future__ import annotations

import os
import base64
from dataclasses import dataclass
from typing import Dict, List

from openai import OpenAI
from dotenv import load_dotenv

from prompts import AGENT_ROLES, SYSTEM_PROMPT

load_dotenv()


@dataclass
class AgentOutput:
    name: str
    content: str


class LLMOrchestrator:
    def __init__(self, model: str = "gemini-2.5-flash", temperature: float = 0.7) -> None:
        self.model = model
        self.temperature = temperature
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base_url = os.getenv("OPENAI_BASE_URL", "").strip() or None
        self.client = OpenAI(api_key=self.api_key, base_url=self.base_url) if self.api_key else None
        self.last_error = ""

    @property
    def available(self) -> bool:
        return self.client is not None

    def _call_llm(self, system_prompt: str, user_prompt: str) -> str:
        if not self.client:
            return self._fallback_generate(system_prompt, user_prompt)

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                temperature=self.temperature,
            )
            self.last_error = ""
            return response.choices[0].message.content.strip()
        except Exception as e:
            self.last_error = str(e)
            return self._fallback_generate(system_prompt, user_prompt)

    def _fallback_generate(self, system_prompt: str, user_prompt: str) -> str:
        # Local fallback keeps the app runnable without external API calls.
        joined = f"{system_prompt}\n\n{user_prompt}"
        return (
            "【离线演示模式】未检测到 OPENAI_API_KEY，以下为规则生成结果。\n"
            "可设置环境变量后切换到真实多智能体推理。\n\n"
            f"基于输入摘要：{joined[:600]}\n\n"
            "建议：\n"
            "1) 明确作品主题与读者对象。\n"
            "2) 把图像元素转成可叙事细节（光线、材质、动作、情绪）。\n"
            "3) 先写核心段，再扩展前后文。\n"
        )

    def describe_image(self, image_bytes: bytes, filename: str, mime_type: str = "image/jpeg") -> str:
        if not self.client:
            return (
                f"【离线图片解析】{filename}\n"
                "无法调用视觉模型。请设置 OPENAI_API_KEY 后启用真实图像理解。"
            )

        try:
            b64 = base64.b64encode(image_bytes).decode("ascii")
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "user",
                        "content": [
                            {
                                "type": "text",
                                "text": (
                                    "请对这张图做创作导向分析，输出四部分：\n"
                                    "1) 场景要素\n2) 情绪氛围\n3) 可用意象\n4) 可写入文本的细节"
                                ),
                            },
                            {
                                "type": "image_url",
                                "image_url": {"url": f"data:{mime_type};base64,{b64}"},
                            },
                        ],
                    }
                ],
                temperature=0.3,
            )
            self.last_error = ""
            return response.choices[0].message.content.strip()
        except Exception as e:
            self.last_error = str(e)
            return (
                f"【图片解析失败】{filename}\n"
                "当前无法连接模型服务，已跳过该图。请检查网络或 API Key 后重试。"
            )

    def run_multi_agent(
        self,
        user_goal: str,
        current_draft: str,
        multimodal_context: str,
        agent_sequence: List[str],
    ) -> List[AgentOutput]:
        outputs: List[AgentOutput] = []
        shared_context = (
            f"用户目标：\n{user_goal}\n\n"
            f"当前文稿：\n{current_draft or '（空）'}\n\n"
            f"多模态上下文：\n{multimodal_context or '（无）'}\n\n"
            "请基于你的角色产出可执行结果。"
        )

        for agent_name in agent_sequence:
            role_prompt = AGENT_ROLES[agent_name]
            prior = "\n\n".join([f"{o.name}输出：\n{o.content}" for o in outputs]) or "（无）"
            prompt = f"{shared_context}\n\n前序智能体结果：\n{prior}"
            content = self._call_llm(
                system_prompt=f"{SYSTEM_PROMPT}\n\n{role_prompt}",
                user_prompt=prompt,
            )
            outputs.append(AgentOutput(name=agent_name, content=content))
        return outputs

    def synthesize_final(self, user_goal: str, draft: str, agent_outputs: List[AgentOutput]) -> str:
        packed = "\n\n".join([f"{o.name}：\n{o.content}" for o in agent_outputs]) or "（无）"
        prompt = (
            f"用户目标：{user_goal}\n\n"
            f"现有文稿：\n{draft or '（空）'}\n\n"
            f"多智能体结果：\n{packed}\n\n"
            "请输出最终结果，格式如下：\n"
            "1) 阶段判断\n"
            "2) 下一步建议（3条）\n"
            "3) 可直接写入文稿的正文（300-600字）\n"
            "4) 可选标题（3个）"
        )
        return self._call_llm(SYSTEM_PROMPT, prompt)


def build_multimodal_context(image_captions: Dict[str, str]) -> str:
    if not image_captions:
        return ""
    lines = []
    for name, caption in image_captions.items():
        lines.append(f"- {name}: {caption}")
    return "图像理解结果：\n" + "\n".join(lines)
