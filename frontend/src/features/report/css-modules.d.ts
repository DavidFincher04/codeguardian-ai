/**
 * Local CSS Module typing for W11 feature styles.
 *
 * `tsconfig.app.json` does not include `vite/client`, so feature CSS Modules
 * need an ambient declaration. Kept in the owned W11 tree so no shared or
 * frozen config file is modified.
 */
declare module "*.module.css" {
  const classes: { readonly [key: string]: string };
  export default classes;
}
