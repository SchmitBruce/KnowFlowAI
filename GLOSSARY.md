# KnowFlow AI

面向个人学习者与知识工作者的智能文档工作台，将静态资料转化为可检索、可对话、可提炼总结、可自测巩固的个人知识体系。

## Language

### 工作空间与知识管理

**Workspace（工作空间）**:
单个用户在系统内管理资料并开展阅读、问答、提炼与自测的个人环境，由首页、**Knowledge Base（知识库）**、AI 对话、文档总结与学习测验五大核心模块组成。
_Avoid_: 租户、团队空间、企业后台

**Knowledge Base（知识库）**:
当前用户管理的全部 **Document（文档）** 及其 **Category（分类）**、**Tag（标签）** 与 **Knowledge Health（知识库健康度）** 的总集合。
_Avoid_: 网盘、资料池、向量库

**Document（文档）**:
纳入 **Knowledge Base（知识库）** 的单份原始资料，具有明确的就绪状态（处理中、已就绪、失败）、单一 **Category（分类）**、零至多个 **Tag（标签）**，以及可选的已保存 **Document Summary（文档总结）**。
_Avoid_: 附件、素材、语料文件

**Category（分类）**:
**Document（文档）** 在 **Knowledge Base（知识库）** 中归属的单一主题分组（每份文档最多归属一个分类，或保持未分类）。
_Avoid_: 所属部门、多级目录树

**Tag（标签）**:
标记在 **Document（文档）** 上的简短关键词，同一份文档可绑定多个标签用于组合检索与筛选。
_Avoid_: 状态徽章、安全级别

**Knowledge Health（知识库健康度）**:
反映 **Knowledge Base（知识库）** 内已就绪、正在处理与处理失败 **Document（文档）** 占比的可用性指标。
_Avoid_: 服务器健康状态、模型在线率

### 智能阅读、问答与总结

**Conversation（对话）**:
围绕单份 **Document（文档）** 或整个 **Knowledge Base（知识库）** 开展的一段连续多轮问答记录，每轮 AI 回复均附带可溯源的 **Citation（引用）**。
_Avoid_: 聊天室、讨论串、工单

**Citation（引用）**:
**Conversation（对话）** 回答、**Key Insight（核心洞察）** 或测验解析中指向原 **Document（文档）** 特定页码与原文片段的证据标记，支持联动 **Document Reader（文档阅读器）** 定位原文。
_Avoid_: 外部参考链接、普通脚注

**Document Reader（文档阅读器）**:
与 **Conversation（对话）**、**Document Summary（文档总结）** 或已交卷的 **Quiz Attempt（测验作答）** 解析并排展示 **Document（文档）** 原版式或分页正文的对照阅读视图，支持翻页、缩放、**Citation（引用）** 定位以及针对选中文本发起快捷提问或提炼 **Key Insight（核心洞察）**。
_Avoid_: 纯文本抽屉弹窗、文件属性框

**Document Summary（文档总结）**:
针对单份 **Document（文档）** 生成、支持人工修订并可持久化回 **Knowledge Base（知识库）** 的提炼成果，包含 **Full Summary（全文总结）** 与 **Key Insight（核心洞察）** 两部分。
_Avoid_: 文件备注、文件简介

**Full Summary（全文总结）**:
**Document Summary（文档总结）** 中以连贯段落概括全篇 **Document（文档）** 核心背景、结构与主旨的摘要正文。
_Avoid_: 章节目录

**Key Insight（核心洞察）**:
**Document Summary（文档总结）** 中从 **Document（文档）** 提炼出的结构化关键结论、核心论据与重要概念要点条目，每条可附带指向原文页码的 **Citation（引用）**。
_Avoid_: 个人笔记、随手批注

### 学习与自测

**Quiz（测验）**:
基于整个 **Knowledge Base（知识库）**、单份 **Document（文档）** 或自定义文本生成的一套持久化自测题卷，包含题量、难度、题型（单选、多选、判断）及可选限时规则。
_Avoid_: 调查问卷、审批表单

**Quiz Attempt（测验作答）**:
用户针对某套 **Quiz（测验）** 进行的一次答题过程与结果记录，包含每题作答情况、耗时、总得分以及带 **Citation（引用）** 的错题解析。
_Avoid_: 浏览记录、操作日志
