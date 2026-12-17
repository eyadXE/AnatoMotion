/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_DEV_INPUT?: string;
  /** Overrides the vision service address; the e2e suite uses its own port. */
  readonly VITE_VISION_HOST?: string;
}
