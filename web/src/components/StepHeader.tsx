import type { StepId } from "../theme";
import { StepIndicator } from "./ui";

export interface StepHeaderProps {
  step: StepId;
  showProgress?: boolean;
}

export function StepHeader({ step, showProgress = true }: StepHeaderProps) {
  return (
    <header
      style={{
        alignItems: "center",
        borderBottom: "1px solid #e2e8f0",
        display: "flex",
        flexDirection: "column",
        gap: 12,
        marginBottom: 24,
        padding: "16px 20px 0",
      }}
    >
      <div style={{ margin: "0 auto", maxWidth: 1120, width: "100%" }}>
        <h1
          style={{
            color: "#047857",
            fontSize: 24,
            fontWeight: 700,
            letterSpacing: "-0.04em",
            margin: 0,
          }}
        >
          Bond
        </h1>
      </div>
      {showProgress && (
        <div style={{ margin: "0 auto", maxWidth: 1120, width: "100%" }}>
          <StepIndicator currentStep={step} onStepClick={() => undefined} />
        </div>
      )}
    </header>
  );
}
