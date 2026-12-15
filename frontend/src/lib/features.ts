/**
 * Features kept out of the current release. Their code stays in place; switching a flag back
 * to true shows them again (with the matching backend setting, when there is one).
 */
export const FEATURES = {
  /**
   * Directory provisioning (SCIM) in Settings > Instance. On hold until it is tested with real
   * directories; the backend also refuses it unless `SCIM_ENABLED=true`.
   */
  scim: false,
} as const;
