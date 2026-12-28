/**
 * Ambient type declaration for CSS Modules (owner W9).
 *
 * W8's frozen `src` configuration does not include `vite/client` types, so
 * feature-local CSS Modules are typed here. This file lives in W9's owned
 * workspace feature directory and applies project-wide through `tsconfig.app`.
 */
declare module "*.module.css" {
  const classes: Readonly<Record<string, string>>;
  export default classes;
}
