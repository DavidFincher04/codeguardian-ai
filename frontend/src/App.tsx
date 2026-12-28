import { BrowserRouter } from "react-router-dom";

import { AppRoutes } from "./app/router";

/** W0 placeholder shell. Owner W8 replaces it with providers and layout. */
export function App() {
  return (
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  );
}
