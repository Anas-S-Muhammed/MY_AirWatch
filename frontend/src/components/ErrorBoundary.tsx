import { Component, type ReactNode } from "react";

interface ErrorBoundaryProps {
  children: ReactNode;
  fallbackTitle: string;
}

interface ErrorBoundaryState {
  hasError: boolean;
}

/**
 * Localizes render failures (lazy chart chunk, Leaflet map) so one broken
 * widget cannot blank the whole dashboard.
 */
export default class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false };

  static getDerivedStateFromError(): ErrorBoundaryState {
    return { hasError: true };
  }

  componentDidCatch(error: Error) {
    console.error(`[ErrorBoundary] ${this.props.fallbackTitle}:`, error.message);
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="alert-panel" role="alert">
          <div>
            <b>{this.props.fallbackTitle}</b>
            <p>This view failed to render. Reload the page to try again.</p>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
