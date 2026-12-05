import { Component, type ErrorInfo, type ReactNode } from "react";

export class ErrorBoundary extends Component<
  { children: ReactNode },
  { hasError: boolean }
> {
  state = { hasError: false };

  static getDerivedStateFromError() {
    return { hasError: true };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error("Solar-Grid AI UI error", error, info);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="main-content">
          <div className="data-notice data-notice--error" role="alert">
            <div className="data-notice__body">
              <div className="data-notice__title">Something went wrong</div>
              <div className="data-notice__message">
                The dashboard hit an unexpected rendering error. Refresh the page to
                reconnect to the plant API.
              </div>
            </div>
            <button
              type="button"
              className="btn btn--sm"
              onClick={() => window.location.reload()}
            >
              Reload
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
