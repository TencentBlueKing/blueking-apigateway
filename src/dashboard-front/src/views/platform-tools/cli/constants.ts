export const CLI_TAB_NAME = {
  OVERVIEW: 'overview',
  QUICKSTART: 'quickstart',
  ADVANCED: 'advanced',
  SKILL_GUIDE: 'skill-guide',
} as const;

export type CliTabName = (typeof CLI_TAB_NAME)[keyof typeof CLI_TAB_NAME];
