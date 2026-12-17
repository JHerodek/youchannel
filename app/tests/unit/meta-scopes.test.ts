// @vitest-environment node
// Escopos da Meta (RF-32, F6-2-T02b): a leitura de comentários do Instagram pede a permissão.
import { describe, expect, it } from 'vitest'
import { META_SCOPES } from '../../src/main/oauth/meta'

describe('escopos da Meta', () => {
  it('pede instagram_manage_comments para ler comentários (RF-32)', () => {
    expect(META_SCOPES).toContain('instagram_manage_comments')
    expect(META_SCOPES).toContain('instagram_content_publish')
  })
})
