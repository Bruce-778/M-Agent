from __future__ import annotations

import base64
import os
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List
from urllib.parse import urlparse

from dotenv import load_dotenv
from openai import OpenAI

from prompts import AGENT_ROLES, SYSTEM_PROMPT

load_dotenv()


@dataclass
class AgentOutput:
    name: str
    content: str


class LLMOrchestrator:
    def __init__(self, model: str | None = None, temperature: float = 0.7) -> None:
        self.temperature = temperature
        self.api_key = os.getenv("OPENAI_API_KEY", "").strip()
        self.base_url = self._clean_base_url(os.getenv("OPENAI_BASE_URL", ""))
        self.model = (model or os.getenv("OPENAI_MODEL", "").strip() or self._guess_default_model()).strip()
        self.timeout_seconds = self._parse_timeout(os.getenv("OPENAI_TIMEOUT_SECONDS", "45"))
        self.client = (
            OpenAI(
                api_key=self.api_key,
                base_url=self.base_url,
                timeout=self.timeout_seconds,
                max_retries=0,
            )
            if self.api_key
            else None
        )
        self.last_error = ""
        self.last_success_at = ""

    @staticmethod
    def _clean_base_url(raw: str) -> str | None:
        cleaned = raw.strip().rstrip("/")
        return cleaned or None

    @staticmethod
    def _parse_timeout(raw: str) -> float:
        try:
            value = float(raw)
        except (TypeError, ValueError):
            return 45.0
        return min(max(value, 10.0), 120.0)

    def _guess_default_model(self) -> str:
        base = (self.base_url or "").lower()
        if "gemini" in base:
            return "gemini-2.5-flash"
        if "deepseek" in base:
            return "deepseek-chat"
        if "claude" in base or "anthropic" in base:
            return "claude-3-7-sonnet"
        return "gpt-4.1-mini"

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    @property
    def available(self) -> bool:
        return bool(self.client and self.last_success_at and not self.last_error)

    @property
    def provider_host(self) -> str:
        if not self.base_url:
            return "api.openai.com"
        return urlparse(self.base_url).netloc or self.base_url

    @property
    def provider_path(self) -> str:
        if not self.base_url:
            return "/v1"
        return urlparse(self.base_url).path or "/"

    @property
    def friendly_last_error(self) -> str:
        return self._friendly_error(self.last_error)

    def status_snapshot(self) -> Dict[str, str]:
        if not self.configured:
            return {
                "mode": "offline",
                "title": "离线演示模式",
                "detail": "未读取到 OPENAI_API_KEY，当前会使用本地规则结果完成演示。",
                "provider": self.provider_host,
                "endpoint": self.provider_path,
                "model": self.model,
                "raw_error": "",
            }
        if self.last_error:
            return {
                "mode": "error",
                "title": "模型调用失败",
                "detail": self.friendly_last_error,
                "provider": self.provider_host,
                "endpoint": self.provider_path,
                "model": self.model,
                "raw_error": self.last_error.strip(),
            }
        if self.last_success_at:
            return {
                "mode": "online",
                "title": "在线模型可用",
                "detail": f"最近一次调用已成功返回，时间：{self.last_success_at}。",
                "provider": self.provider_host,
                "endpoint": self.provider_path,
                "model": self.model,
                "raw_error": "",
            }
        return {
            "mode": "configured",
            "title": "API 已配置，等待验证",
            "detail": "已读取到 API Key 和接口地址；点击“测试模型连接”或直接发起一次协作即可验证。",
            "provider": self.provider_host,
            "endpoint": self.provider_path,
            "model": self.model,
            "raw_error": "",
        }

    def run_healthcheck(self) -> tuple[bool, str]:
        if not self.client:
            return False, "当前未配置 OPENAI_API_KEY。"
        result = self._call_llm("你是一个连接测试助手。", "只回复：连接成功")
        if self.last_error:
            return False, self.friendly_last_error
        return True, result

    @staticmethod
    def _safe_content(msg_content) -> str:
        if isinstance(msg_content, str):
            return msg_content.strip()
        if isinstance(msg_content, list):
            parts = []
            for item in msg_content:
                if isinstance(item, dict) and item.get("type") == "text":
                    parts.append(str(item.get("text", "")).strip())
            return "\n".join([p for p in parts if p]).strip()
        return str(msg_content or "").strip()

    def _friendly_error(self, error_text: str) -> str:
        if not error_text.strip():
            return ""
        lowered = error_text.lower()
        if "insufficient_user_quota" in lowered or "额度不足" in error_text or "quota" in lowered:
            return "当前接口返回 403，账户额度不足。请在服务商后台充值、切换可用 Key，或更换可用线路。"
        if "invalid_api_key" in lowered or "incorrect api key" in lowered or ("api key" in lowered and "invalid" in lowered):
            return "API Key 无效或已失效，请检查 .env 中的 OPENAI_API_KEY。"
        if "model_not_found" in lowered or "does not exist" in lowered or "unsupported model" in lowered:
            return f"模型 `{self.model}` 不可用。请检查 OPENAI_MODEL，或在侧边栏改成服务商支持的模型名。"
        if "401" in lowered or "unauthorized" in lowered:
            return "鉴权失败，请检查 API Key 是否正确、是否具备当前模型权限。"
        if "403" in lowered or "forbidden" in lowered:
            return "服务端拒绝了本次请求，请检查账户权限、模型权限或当前套餐限制。"
        if "timed out" in lowered or "timeout" in lowered:
            return "连接模型服务超时，请检查网络或稍后重试。"
        if "connection" in lowered or "connect" in lowered or "dns" in lowered:
            return "当前无法连接到模型服务，请检查 OPENAI_BASE_URL、网络代理或服务可用性。"
        return error_text.strip()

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
                timeout=self.timeout_seconds,
            )
            self.last_error = ""
            self.last_success_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            content = self._safe_content(response.choices[0].message.content)
            return content or "模型返回为空，请尝试调整目标后重试。"
        except Exception as e:
            self.last_error = str(e)
            return self._fallback_generate(system_prompt, user_prompt)

    def _fallback_generate(self, system_prompt: str, user_prompt: str) -> str:
        # Local fallback keeps the app runnable without external API calls.
        joined = f"{system_prompt}\n\n{user_prompt}"
        if not self.configured:
            header = "【离线演示模式】未检测到 OPENAI_API_KEY，以下为规则生成结果。"
            detail = "可在 .env 中设置 OPENAI_API_KEY / OPENAI_BASE_URL / OPENAI_MODEL 后切换到在线推理。"
        else:
            header = "【在线模型调用失败，已切换到安全兜底结果】"
            detail = f"失败原因：{self.friendly_last_error or '未知错误'}"
        if "教案" in joined or "教学设计" in joined:
            return (
                f"{header}\n"
                f"{detail}\n\n"
                "# 数据安全课程教案\n\n"
                "## 一、课程基本信息\n"
                "- 授课对象：初中学生\n"
                "- 课时安排：1 课时（45 分钟）\n"
                "- 课程主题：数据安全与个人信息保护\n"
                "- 课程类型：信息科技/网络安全主题课\n\n"
                "## 二、学情分析\n"
                "初中学生已经能够熟练使用手机、平板和网络应用，但对账号密码、个人信息、云端文件、"
                "网络诈骗和数据泄露的风险认识不足。本课通过生活化案例和课堂活动，引导学生理解数据安全与日常学习生活的关系。\n\n"
                "## 三、教学目标\n"
                "1. 知识目标：理解数据安全、个人信息、账号密码、备份等基本概念。\n"
                "2. 能力目标：能够识别常见数据安全风险，并提出基本防护方法。\n"
                "3. 情感目标：形成保护个人信息、尊重他人数据和规范使用网络的意识。\n\n"
                "## 四、教学重点与难点\n"
                "- 教学重点：认识数据泄露风险，掌握密码保护、谨慎授权、备份和防诈骗等方法。\n"
                "- 教学难点：把抽象的数据安全概念转化为学生可执行的日常行为。\n\n"
                "## 五、教学准备\n"
                "- 课件：数据安全案例、风险图片、课堂问题。\n"
                "- 活动材料：数据安全判断卡、情境任务单。\n"
                "- 设备：多媒体屏幕、学生记录纸。\n\n"
                "## 六、教学过程\n\n"
                "| 教学环节 | 教师活动 | 学生活动 | 设计意图 | 时间 |\n"
                "|---|---|---|---|---|\n"
                "| 导入 | 展示“账号被盗、照片误传、陌生链接中奖”等案例，提问：这些事情为什么危险？ | 回答生活中见过的数据风险。 | 从真实场景引出主题。 | 5 分钟 |\n"
                "| 概念讲解 | 解释数据安全、个人信息、数据泄露的含义。 | 记录关键词，举例说明自己的数据。 | 建立基础概念。 | 8 分钟 |\n"
                "| 风险识别 | 出示 4 个情境：弱密码、随意扫码、公共电脑保存账号、陌生链接填信息。 | 小组判断风险并说明理由。 | 训练风险识别能力。 | 12 分钟 |\n"
                "| 方法学习 | 总结四个方法：强密码、少授权、不乱点、勤备份。 | 完成“安全做法配对”任务。 | 把知识转为可执行方法。 | 10 分钟 |\n"
                "| 巩固应用 | 发放任务单：为一名同学设计数据安全提醒清单。 | 小组完成并展示。 | 强化迁移应用。 | 7 分钟 |\n"
                "| 小结 | 总结：数据有价值，安全靠习惯。 | 说出自己今天要改变的一个上网习惯。 | 形成安全意识。 | 3 分钟 |\n\n"
                "## 七、课堂活动任务单\n"
                "请判断以下行为是否安全，并写出改进建议：\n"
                "1. 用生日作为所有账号密码。\n"
                "2. 在公共电脑上登录网盘后直接离开。\n"
                "3. 收到陌生链接后填写姓名、学校和手机号。\n"
                "4. 定期把重要学习资料备份到安全位置。\n\n"
                "## 八、课堂小结\n"
                "数据安全不是离我们很远的技术问题，而是每一次登录、分享、下载和保存时都需要做出的安全选择。\n\n"
                "## 九、课后作业\n"
                "请回家检查自己的一个常用账号，完成三件事：修改为强密码、关闭不必要授权、整理并备份一份重要学习资料。\n\n"
                "## 十、板书设计\n"
                "数据安全：保护个人信息和重要数据\n"
                "- 识别风险：弱密码、乱扫码、乱授权、陌生链接\n"
                "- 防护方法：强密码、少授权、不乱点、勤备份\n"
                "- 核心意识：我的数据我保护，别人的数据要尊重\n"
            )
        return (
            f"{header}\n"
            f"{detail}\n\n"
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
                "未检测到 OPENAI_API_KEY，当前无法调用视觉模型。"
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
                timeout=self.timeout_seconds,
            )
            self.last_error = ""
            self.last_success_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            content = self._safe_content(response.choices[0].message.content)
            return content or f"【图片解析提示】{filename}\n模型返回为空，可稍后重试。"
        except Exception as e:
            self.last_error = str(e)
            return (
                f"【图片解析失败】{filename}\n"
                f"当前无法完成视觉模型调用：{self.friendly_last_error or '未知错误'}"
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

    def _artifact_instruction(self, user_goal: str) -> str:
        if any(word in user_goal for word in ("教案", "教学设计", "课程设计", "上课")):
            return (
                "用户要的是一份可直接授课使用的教案。最终结果必须直接输出完整教案，"
                "不要输出阶段判断、下一步建议、智能体过程或创作说明。\n"
                "教案建议结构：\n"
                "# 教案标题\n"
                "## 一、课程基本信息\n"
                "包含授课对象、课时、主题、课程类型。\n"
                "## 二、学情分析\n"
                "贴合学生年龄和认知特点。\n"
                "## 三、教学目标\n"
                "包含知识目标、能力目标、情感态度与价值观目标。\n"
                "## 四、教学重点与难点\n"
                "明确重点、难点及突破方式。\n"
                "## 五、教学准备\n"
                "列出课件、案例、活动材料、板书或设备。\n"
                "## 六、教学过程\n"
                "用表格呈现：教学环节、教师活动、学生活动、设计意图、时间安排。\n"
                "## 七、课堂活动或任务单\n"
                "给出学生可直接参与的活动。\n"
                "## 八、课堂小结\n"
                "提炼本课核心。\n"
                "## 九、课后作业\n"
                "给出可操作作业。\n"
                "## 十、板书设计\n"
                "用简洁结构展示板书。"
            )
        if any(word in user_goal for word in ("脚本", "短视频", "视频")):
            return "用户要的是脚本。最终结果必须直接输出可拍摄脚本，包含镜头、画面、旁白/台词、时长和转场。"
        if any(word in user_goal for word in ("方案", "策划", "活动")):
            return "用户要的是方案/策划。最终结果必须直接输出完整方案，包含背景目标、对象、流程、分工、物料、风险和评估。"
        if any(word in user_goal for word in ("文案", "宣传", "推文", "公众号")):
            return "用户要的是文案。最终结果必须直接输出可发布文案，包含标题、正文、亮点表达和行动号召。"
        return (
            "请先判断用户真正需要的成品类型，然后直接输出该成品。"
            "不要输出阶段判断、下一步建议、智能体过程或多智能体结果。"
        )

    def synthesize_final(self, user_goal: str, draft: str, agent_outputs: List[AgentOutput]) -> str:
        packed = "\n\n".join([f"{o.name}：\n{o.content}" for o in agent_outputs]) or "（无）"
        prompt = (
            f"用户目标：{user_goal}\n\n"
            f"现有文稿：\n{draft or '（空）'}\n\n"
            f"协作角色产出的参考材料（只供你吸收，不要原样展示）：\n{packed}\n\n"
            f"{self._artifact_instruction(user_goal)}\n\n"
            "最终输出要求：\n"
            "1. 只输出最终成品正文，不要出现“阶段判断”“下一步建议”“多智能体结果”“我是总控编排器”等过程性文字。\n"
            "2. 必须紧扣用户输入，不要把教案写成讲稿、建议清单或泛泛说明。\n"
            "3. 如果用户已经给出授课对象、主题、年级、场景，要全部体现在成品中。\n"
            "4. 内容要完整、结构清晰、可以直接复制到文稿使用。"
        )
        return self._call_llm(SYSTEM_PROMPT, prompt)


def build_multimodal_context(image_captions: Dict[str, str]) -> str:
    if not image_captions:
        return ""
    lines = []
    for name, caption in image_captions.items():
        lines.append(f"- {name}: {caption}")
    return "图像理解结果：\n" + "\n".join(lines)
