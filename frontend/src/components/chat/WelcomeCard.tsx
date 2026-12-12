import type { ReactNode } from "react";
import {
  BookIcon,
  ChatIcon,
  GaugeIcon,
  SparkIcon,
} from "@/components/icons/AppIcons";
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
    <span className="wp-bubble" />
    <span className="wp-line" style={{ width: "86%" }} />
    <span className="wp-row">
      <span className="wp-img" />
      <span className="wp-col">
        <span className="wp-line" style={{ width: "100%" }} />
        <span className="wp-line" style={{ width: "70%" }} />
      </span>
    </span>
  </>
);

const DocsPreview = (
  <>
    <span className="wp-file">
      <span className="wp-file-ico" />
      <span className="wp-line" style={{ width: "54%" }} />
      <span className="wp-tag">已完成</span>
    </span>
    <span className="wp-chunks">
      {[72, 48, 90, 60].map((w, i) => (
        <span key={i} className="wp-chunk" style={{ width: `${w}%` }} />
      ))}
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
                title="点击填入输入框"
              >
                <ChatIcon />
                <span>{q}</span>
                <span className="welcome-question-arrow" aria-hidden="true">
                  →
                </span>
              </button>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}
