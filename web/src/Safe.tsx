import { Component, type ReactNode } from 'react'

/** If one page cannot be drawn, the menu stays and the others still work. */
export class Safe extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <>
        <h1>This page could not be shown</h1>
        <p>Reload it. If that does not help, stop the dashboard and start it again.</p>
      </>
    )
  }
}
