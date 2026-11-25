import React, { useCallback, useEffect, useRef, useState } from 'react';
import { generateQuiz, listDocuments } from './data';
import { apiErrorMessage, getAccessToken } from './auth';
import { DIFFICULTY_LABELS, localizeServerMessage } from './labels';

const OPTION_LETTERS = ['A', 'B', 'C', 'D'];

function SetupForm({ documents, onGenerate, generating, error, onDismissError }) {
  const [documentId, setDocumentId] = useState('');
  const [count, setCount] = useState(5);
  const [difficulty, setDifficulty] = useState('medium');

  const readyDocuments = documents.filter((document) => document.status === 'ready');

  return (
    <section className="quiz-setup" aria-labelledby="quiz-setup-heading">
      <h2 id="quiz-setup-heading">从知识库出题</h2>
      <p className="page-subtitle">
        选择出题范围和题量，AI 会基于已解析的文档内容生成单选题，并给出答案与解析。
      </p>

      {error ? (
        <div className="banner banner-error" role="alert">
          <span>{error}</span>
          <button
            type="button"
            className="icon-button"
            aria-label="关闭错误提示"
            onClick={onDismissError}
          >
            ×
          </button>
        </div>
      ) : null}

      <div className="quiz-form">
        <label className="field">
          <span>出题范围</span>
          <select
            value={documentId}
            aria-label="出题范围"
            onChange={(event) => setDocumentId(event.target.value)}
          >
            <option value="">全部知识库</option>
            {readyDocuments.map((document) => (
              <option key={document.id} value={document.id}>
                {document.filename}
              </option>
            ))}
          </select>
        </label>

        <label className="field">
          <span>题目数量</span>
          <input
            type="number"
            min="1"
            max="20"
            value={count}
            aria-label="题目数量"
            onChange={(event) => {
              const next = Number(event.target.value);
              setCount(Number.isNaN(next) ? 1 : Math.min(20, Math.max(1, next)));
            }}
          />
        </label>

        <label className="field">
          <span>难度</span>
          <select
            value={difficulty}
            aria-label="难度"
            onChange={(event) => setDifficulty(event.target.value)}
          >
            {Object.entries(DIFFICULTY_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>

        <button
          type="button"
          className="primary-button"
          disabled={generating}
          onClick={() => onGenerate({ documentId: documentId || null, count, difficulty })}
        >
          {generating ? '正在出题…' : '开始出题'}
        </button>
      </div>

      {readyDocuments.length === 0 ? (
        <p className="quiz-hint">知识库中还没有“已就绪”的文档，请先到知识库页面上传。</p>
      ) : null}
    </section>
  );
}

function OptionButton({ option, index, answer, selected, locked, onSelect }) {
  const isAnswer = index === answer;
  const isSelected = index === selected;
  let className = 'quiz-option';
  if (locked) {
    if (isAnswer) className += ' is-correct';
    else if (isSelected) className += ' is-wrong';
    else className += ' is-muted';
  }
  return (
    <button type="button" className={className} disabled={locked}
      onClick={() => onSelect(index)}
      aria-label={`选项 ${OPTION_LETTERS[index]}：${option}`}
      aria-pressed={isSelected}
    >
      <span className="option-letter" aria-hidden="true">
        {OPTION_LETTERS[index]}
      </span>
      <span className="option-text">{option}</span>
      {locked && isAnswer ? <span className="option-mark correct">✓</span> : null}
      {locked && isSelected && !isAnswer ? <span className="option-mark wrong">✗</span> : null}
    </button>
  );
}

function QuestionCard({
  question,
  index,
  total,
  selected,
  onSelect,
  onPrev,
  onNext,
  onFinish,
}) {
  const locked = selected !== null;
  const progress = Math.round(((index + 1) / total) * 100);
  return (
    <section className="quiz-player" aria-label={`第 ${index + 1} 题`}>
      <div className="quiz-progress-row">
        <span>
          第 {index + 1} / {total} 题
        </span>
        <span>{progress}% 已完成</span>
      </div>
      <div
        className="quiz-progress"
        role="progressbar"
        aria-valuenow={progress}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="quiz-progress-fill" style={{ width: `${progress}%` }} />
      </div>

      <h2 className="quiz-question">{question.question}</h2>

      <div className="quiz-options">
        {question.options.map((option, optionIndex) => (
          <OptionButton
            key={optionIndex}
            option={option}
            index={optionIndex}
            answer={question.answer_index}
            selected={selected}
            locked={locked}
            onSelect={onSelect}
          />
        ))}
      </div>

      {locked ? (
        <>
          <div className={`quiz-verdict ${selected === question.answer_index ? 'correct' : 'wrong'}`}>
            {selected === question.answer_index ? '回答正确！' : '回答错误。'}
          </div>
          <div className="quiz-explanation">
            <strong>解析：</strong>
            {question.explanation || '文档中未提供更多说明。'}
            {question.source_document ? (
              <span className="quiz-source">
                来源：{question.source_document}
                {question.source_page ? ` 第 ${question.source_page} 页` : ''}
              </span>
            ) : null}
          </div>
        </>
      ) : null}

      <div className="quiz-nav">
        <button type="button" className="ghost-button" disabled={index === 0} onClick={onPrev}>
          上一题
        </button>
        {index + 1 < total ? (
          <button
            type="button"
            className="primary-button"
            disabled={!locked}
            onClick={onNext}
          >
            下一题
          </button>
        ) : (
          <button
            type="button"
            className="primary-button"
            disabled={!locked}
            onClick={onFinish}
          >
            查看结果
          </button>
        )}
      </div>
    </section>
  );
}

function Summary({ questions, answers, onRetrySame, onNewQuiz }) {
  const correct = questions.reduce(
    (sum, question, index) => sum + (answers[index] === question.answer_index ? 1 : 0),
    0
  );
  const percent = Math.round((correct / questions.length) * 100);
  return (
    <section className="quiz-summary" aria-label="测验结果">
      <h2>测验完成</h2>
      <p className="quiz-score">
        答对 <strong>{correct}</strong> / {questions.length} 题（{percent}%）
      </p>
      <ul className="quiz-recap">
        {questions.map((question, index) => (
          <li
            key={index}
            className={answers[index] === question.answer_index ? 'correct' : 'wrong'}
          >
            <span className="recap-mark" aria-hidden="true">
              {answers[index] === question.answer_index ? '✓' : '×'}
            </span>
            <span className="recap-question">{question.question}</span>
          </li>
        ))}
      </ul>
      <div className="quiz-nav">
        <button type="button" className="ghost-button" onClick={onRetrySame}>
          再做一遍
        </button>
        <button type="button" className="primary-button" onClick={onNewQuiz}>
          重新出题
        </button>
      </div>
    </section>
  );
}

function QuizView() {
  const [documents, setDocuments] = useState([]);
  const [quiz, setQuiz] = useState(null);
  const [answers, setAnswers] = useState([]);
  const [current, setCurrent] = useState(0);
  const [finished, setFinished] = useState(false);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState(null);
  const listLoadedRef = useRef(false);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const page = await listDocuments({ page: 1, pageSize: 50 });
        if (!cancelled) setDocuments(page.documents || []);
      } catch (fetchError) {
        // The picker can still show 全部知识库 even if the list fails.
        if (!cancelled && getAccessToken()) {
          setError({ message: apiErrorMessage(fetchError) });
        }
      } finally {
        listLoadedRef.current = true;
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const handleGenerate = useCallback(async ({ documentId, count, difficulty }) => {
    setGenerating(true);
    setError(null);
    try {
      const response = await generateQuiz({ documentId, count, difficulty });
      setQuiz(response);
      setAnswers(new Array(response.questions.length).fill(null));
      setCurrent(0);
      setFinished(false);
    } catch (generateError) {
      if (getAccessToken()) {
        setError({
          message: localizeServerMessage(apiErrorMessage(generateError)),
        });
      }
    } finally {
      setGenerating(false);
    }
  }, []);

  const selectAnswer = (optionIndex) => {
    setAnswers((previous) => {
      const next = previous.slice();
      next[current] = optionIndex;
      return next;
    });
  };

  if (!quiz) {
    return (
      <div className="page-container quiz-page">
        <header className="page-header">
          <div>
            <h1>智能出题</h1>
            <p className="page-subtitle">根据知识库内容自动出题并作答，检验学习效果。</p>
          </div>
        </header>
        <SetupForm
          documents={documents}
          onGenerate={handleGenerate}
          generating={generating}
          error={error ? error.message : null}
          onDismissError={() => setError(null)}
        />
        {generating ? (
          <div className="quiz-loading" role="status">
            <span className="typing-indicator" aria-label="正在出题">
              <span />
              <span />
              <span />
            </span>
            <p>正在根据知识库内容编写题目…</p>
          </div>
        ) : null}
      </div>
    );
  }

  if (finished) {
    return (
      <div className="page-container quiz-page">
        <Summary
          questions={quiz.questions}
          answers={answers}
          onRetrySame={() => {
            setAnswers(new Array(quiz.questions.length).fill(null));
            setCurrent(0);
            setFinished(false);
          }}
          onNewQuiz={() => setQuiz(null)}
        />
      </div>
    );
  }

  const question = quiz.questions[current];
  return (
    <div className="page-container quiz-page">
      <header className="page-header">
        <div>
          <h1>智能出题</h1>
          <p className="page-subtitle">
            {quiz.generated_by === 'fallback'
              ? '离线抽取式题目（未调用大模型）'
              : `来源：${quiz.source_documents.join('、')}`}
          </p>
        </div>
        <div className="page-actions">
          <button type="button" className="ghost-button" onClick={() => setQuiz(null)}>
            放弃本次测验
          </button>
        </div>
      </header>

      {quiz.message ? (
        <div className="banner banner-info" role="status">
          <span>{quiz.message}</span>
        </div>
      ) : null}
      {quiz.questions.length === 0 ? (
        <div className="empty-state">
          <p>没能生成题目，请稍后重试或调整出题范围。</p>
        </div>
      ) : (
        <QuestionCard
          question={question}
          index={current}
          total={quiz.questions.length}
          selected={answers[current]}
          onSelect={selectAnswer}
          onPrev={() => setCurrent((index) => Math.max(0, index - 1))}
          onNext={() => setCurrent((index) => Math.min(quiz.questions.length - 1, index + 1))}
          onFinish={() => setFinished(true)}
        />
      )}
    </div>
  );
}

export default QuizView;
