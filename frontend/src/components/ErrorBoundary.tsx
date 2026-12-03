import React, { type ErrorInfo, type ReactNode } from "react";

interface Props {
  children: ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export class ErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error("Uncaught runtime error caught by ErrorBoundary:", error, errorInfo);
  }

  handleReload = () => {
    window.location.reload();
  };

  handleReset = () => {
    window.location.hash = "";
    this.setState({ hasError: false, error: null });
  };

  render() {
    if (this.state.hasError) {
      return (
        <div style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          minHeight: "100vh",
          padding: "24px",
          fontFamily: "-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
          background: "#130F17",
          color: "#EFEBF2"
        }}>
          <div style={{
            maxWidth: "520px",
            width: "100%",
            background: "#1C1622",
            border: "1px solid #32283C",
            borderRadius: "12px",
            padding: "28px",
            boxShadow: "0 20px 40px rgba(0,0,0,0.4)"
          }}>
            <div style={{ display: "flex", alignItems: "center", gap: "10px", marginBottom: "16px" }}>
              <span style={{
                display: "inline-flex",
                alignItems: "center",
                justifyContent: "center",
                width: "32px",
                height: "32px",
                borderRadius: "8px",
                background: "#382026",
                color: "#DF8A98",
                fontWeight: 700
              }}>!</span>
              <h2 style={{ margin: 0, fontSize: "18px", color: "#EFEBF2" }}>Application Encountered an Issue</h2>
            </div>
            <p style={{ margin: "0 0 16px 0", fontSize: "13.5px", color: "#B3A8BC", lineHeight: 1.5 }}>
              A client-side error occurred. You can reload the page or return to the main dashboard.
            </p>
            {this.state.error?.message ? (
              <pre style={{
                background: "#130F17",
                border: "1px solid #32283C",
                borderRadius: "8px",
                padding: "12px",
                fontSize: "12px",
                color: "#DF8A98",
                overflowX: "auto",
                margin: "0 0 20px 0"
              }}>
                {this.state.error.message}
              </pre>
            ) : null}
            <div style={{ display: "flex", gap: "10px" }}>
              <button
                onClick={this.handleReload}
                style={{
                  flex: 1,
                  padding: "9px 16px",
                  borderRadius: "7px",
                  background: "#C8A2DC",
                  border: "none",
                  color: "#130F17",
                  fontWeight: 600,
                  fontSize: "13px",
                  cursor: "pointer"
                }}
              >
                Reload Page
              </button>
              <button
                onClick={this.handleReset}
                style={{
                  padding: "9px 16px",
                  borderRadius: "7px",
                  background: "#251D2D",
                  border: "1px solid #473A54",
                  color: "#EFEBF2",
                  fontWeight: 500,
                  fontSize: "13px",
                  cursor: "pointer"
                }}
              >
                Return to Queue
              </button>
            </div>
          </div>
        </div>
      );
    }

    return this.props.children;
  }
}
