module.exports = {
  // 仅放行初始提交，避免任意包含 "init" 子串的消息（如 definition / infinite）绕过校验
  ignores: [commit => /^init(\b|:)/i.test(commit.trim())],
  extends: ['@commitlint/config-conventional'],
  rules: {
    'type-enum': [
      2,
      'always',
      [
        'feat',
        'fix',
        'perf',
        'style',
        'docs',
        'test',
        'refactor',
        'build',
        'ci',
        'chore',
        'revert',
        'wip',
        'workflow',
        'types',
      ],
    ],
    'subject-case': [0],
  },
};
