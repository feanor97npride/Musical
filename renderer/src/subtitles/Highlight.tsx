// Legenda Highlight: o verso inteiro na tela, com a palavra atual em destaque.
import { Fragment } from "react";
import { useVideoConfig } from "remotion";
import { fitVerse } from "../fit";
import { wordPop } from "../motion";
import { HIGHLIGHT, textStyle } from "../text";
import type { SubtitleProps } from "../types";
import { SafeArea } from "./SafeArea";

// O espaço entre as palavras é o que deixa o navegador quebrar a linha.
export const Highlight: React.FC<SubtitleProps> = ({ line, current, t, font, below }) => {
  const { width, height } = useVideoConfig();
  if (!line) return null;
  const { size, top } = fitVerse(line.words.map((word) => word.text), width, height, below);
  return (
    <SafeArea top={top}>
      <div style={textStyle(font, size)}>
        {line.words.map((word, index) => (
          <Fragment key={index}>
            {index > 0 && " "}
            <span
              style={{
                color: index === current ? HIGHLIGHT : "#FFFFFF",
                display: "inline-block",
                transform: `scale(${index === current ? wordPop(t, word) : 1})`,
              }}
            >
              {word.text}
            </span>
          </Fragment>
        ))}
      </div>
    </SafeArea>
  );
};
