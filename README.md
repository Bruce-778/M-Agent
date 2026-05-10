# M-Agent — 多模态智能体协同创作平台

**Author: Bruce Tu**

M-Agent 是一个基于 Streamlit 的本地 Web 应用，集成多模态输入、多智能体协作编排、协作房间与文稿共创能力，帮助用户从灵感到定稿完成高质量文本创作。

## 功能

- **用户系统** — 注册 / 登录，密码 PBKDF2 哈希加盐存储（SQLite）
- **多模态输入** — 上传图片并调用视觉模型做创作导向解析
- **多智能体协同** — 导演 / 多模态理解 / 文风 / 情节 / 校对五角色流水线
- **协作房间** — 多人共享同一文稿，基于版本号的冲突检测
- **文稿共创** — 生成结果自动写入可编辑共享文稿区
- **版本管理** — 手动保存与自动版本快照
- **Markdown 预览** — 文稿区内联预览渲染
- **一键导出** — Markdown / Word (.docx) / PDF
- **离线兜底** — 无 API Key 时可完整演示流程

## 技术栈

| 层级 | 技术 |
|------|------|
| 前端 | Streamlit + 自定义 CSS（Gemini 风格暗色主题） |
| 模型 | OpenAI-compatible API（支持 `OPENAI_MODEL` 自定义模型名） |
| 存储 | SQLite（用户、房间、事件） |
| 认证 | PBKDF2-HMAC-SHA256 + 随机盐 |

## 快速开始

```bash
git clone <repo-url> && cd M-Agent
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

浏览器访问 `http://localhost:8501`。

### 一键启动（推荐）

```bash
chmod +x start.sh
./start.sh
```

脚本自动创建虚拟环境、安装依赖并启动。

### 启用真实模型

```bash
cp .env.example .env
# 编辑 .env，填写 OPENAI_API_KEY、OPENAI_BASE_URL，按需补充 OPENAI_MODEL
./start.sh
```

如果已经配置了 API Key 但仍无法在线推理，新的侧边栏「模型诊断」会明确展示是未验证、鉴权失败、额度不足还是模型名不匹配，不再把所有错误都误判成“没配置 key”。

## 目录结构

```
M-Agent/
├── app.py           # 主界面与交互流程
├── agents.py        # 多智能体编排与 LLM 调用
├── auth.py          # 用户注册 / 登录 / 密码安全
├── storage.py       # 协作房间持久化（SQLite）
├── prompts.py       # 系统提示词与角色提示词
├── requirements.txt # 依赖清单
├── start.sh         # 一键启动脚本
└── collab.db        # SQLite 数据库（运行后自动生成）
```

## 使用流程

1. 注册账号并登录
2. 侧边栏创建房间或加入已有房间
3. 设置昵称，上传参考图片并解析
4. 在「协同对话」标签页输入创作目标，启动智能体协作
5. 在「共享文稿」中编辑、保存
6. 通过「导出」标签页下载 Markdown / Word / PDF

## 协作说明

- 每人设置自己的昵称后加入同一房间
- 编辑后点击「保存到房间」
- 若提示冲突，先「同步房间最新版本」再合并保存

## 关闭项目

在运行终端按 `Ctrl + C`，或：

```bash
lsof -i :8501 | awk 'NR>1{print $2}' | xargs kill
```

## License

MIT
