import type { ReactNode } from "react";
import {
  BookIcon,
  ChatIcon,
  FileIcon,
  GaugeIcon,
  QuoteIcon,
  SparkIcon,
} from "@/components/icons/AppIcons";
import { StatusIcon } from "@/components/icons/StatusIcon";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { WELCOME_QUESTIONS } from "@/lib/constants";

interface FeatureProps {
  icon: ReactNode;
  title: string;
  desc: string;
  preview: ReactNode;
  index: number;
}

function Feature({ icon, title, desc, preview, index }: FeatureProps) {
  return (
    <div
      className="welcome-feature"
      style={{ animationDelay: `${120 + index * 90}ms` }}
    >
      <div className="welcome-feature-head">
        <span className="welcome-feature-icon" aria-hidden="true">
          {icon}
        </span>
        <strong>{title}</strong>
      </div>
      <div className="welcome-preview" aria-hidden="true">
        {preview}
      </div>
      <p>{desc}</p>
    </div>
  );
}

const ChatPreview = (
  <>
    <span className="wp-msg is-user">耳机怎么连蓝牙？</span>
    <span className="wp-msg is-bot">按图示三步即可完成配对</span>
  </>
);

const DocsPreview = (
  <>
    <span className="wp-task-head">
      <FileIcon />
      <span className="wp-task-name">QC Ultra 手册.pdf</span>
      <StatusBadge label="处理中" className="status-processing" />
    </span>
    <span className="wp-steps">
      <span className="wp-step is-done">
        <StatusIcon kind="done" size={12} />
        PDF 转 Markdown
      </span>
      <span className="wp-step is-running">
        <StatusIcon kind="loading" size={12} />
        Markdown 图片识别 · 12 / 38
      </span>
    </span>
  </>
);

const TokenPreview = (
  <>
    <span className="wp-num">
      12,480 <em>tokens</em>
    </span>
    <span className="wp-bar">
      <span style={{ flex: 5, background: "var(--c-llm)" }} />
      <span style={{ flex: 2, background: "var(--c-vlm)" }} />
      <span style={{ flex: 2, background: "var(--c-embedding)" }} />
      <span style={{ flex: 1, background: "var(--c-reranker)" }} />
    </span>
    <span className="wp-legend">LLM · VLM · Embedding · Reranker</span>
  </>
);

/** 开场欢迎卡片：自我介绍 + 三大功能 + 可点击的示例问题 */
export function WelcomeCard({
  onPickQuestion,
}: {
  onPickQuestion: (question: string) => void;
}) {
  return (
    <div className="msg bot welcome">
      <div className="avatar bot" aria-hidden="true">
        <SparkIcon />
      </div>
      <div className="bot-body">
        <h2 className="welcome-title">你好，我是 MiniRAG 知识库小助手</h2>
        <p className="welcome-intro">
          我会在本地知识库里检索与你问题相关的<b>文字与插图</b>
          ，再整理成图文穿插的回答。整个系统由三部分组成：
        </p>

        <div className="welcome-features">
          <Feature
            index={0}
            icon={<ChatIcon />}
            title="对话"
            desc="直接提问，实时查看检索进度；可按需开启网络搜索、HyDE 搜索。"
            preview={ChatPreview}
          />
          <Feature
            index={1}
            icon={<BookIcon />}
            title="文档管理"
            desc="上传文档后自动解析、切片并识别图片，可逐块预览入库结果。"
            preview={DocsPreview}
          />
          <Feature
            index={2}
            icon={<GaugeIcon />}
            title="Token 计数板"
            desc="右上角实时统计各模型的 Token 消耗，点开查看明细。"
            preview={TokenPreview}
          />
        </div>

        <div className="welcome-guide">
          <p className="welcome-repo">
            项目开源地址：
            <a
              href="https://github.com/Refone/MiniRAG"
              target="_blank"
              rel="noopener noreferrer"
            >
              GitHub
            </a>
            ；如需夹具文档，可访问{" "}
            <a
              href="https://github.com/Refone/MiniRAG/releases/tag/test-fixtures"
              target="_blank"
              rel="noopener noreferrer"
            >
              Release 发布文件
            </a>
            。
          </p>
          <p>
            系统已录入<b>《Bose QC Ultra 降噪耳机使用手册》</b>
            ，不妨先问问我擅长的问题～
          </p>
          <div className="welcome-questions">
            {WELCOME_QUESTIONS.map((q) => (
              <button
                key={q}
                type="button"
                className="welcome-question"
                onClick={() => onPickQuestion(q)}
                title="点击直接提问"
              >
                <QuoteIcon className="welcome-quote is-open" />
                <span>{q}</span>
                <QuoteIcon className="welcome-quote" />
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
