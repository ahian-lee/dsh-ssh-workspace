// Derived from Yan-Zero/dsh-remote-ssh; modified by ahian-lee. See NOTICE.
import { AhpErrorCodes, SUPPORTED_PROTOCOL_VERSIONS } from '@microsoft/agent-host-protocol'
import { RpcError } from '@microsoft/agent-host-protocol/client'
import { describe, expect, it } from 'vitest'
import {
  ahpProtocolMismatch,
  DSH_AHP_PROTOCOL_VERSIONS,
  formatAhpProtocolMismatch,
  VALIDATED_FORWARD_PROTOCOL_VERSIONS,
} from '../src/transport/ahp-compat.ts'

describe('AHP compatibility policy', () => {
  it('combines SDK-declared and explicitly validated forward protocols without duplicates', () => {
    // Forward-validated protocols lead so a newer Agent Host negotiates the
    // protocol this plugin has exercised, before the SDK's older fallbacks.
    expect(DSH_AHP_PROTOCOL_VERSIONS.slice(0, VALIDATED_FORWARD_PROTOCOL_VERSIONS.length))
      .toEqual([...VALIDATED_FORWARD_PROTOCOL_VERSIONS])
    expect(DSH_AHP_PROTOCOL_VERSIONS).toEqual([...new Set(DSH_AHP_PROTOCOL_VERSIONS)])
    for (const version of SUPPORTED_PROTOCOL_VERSIONS) expect(DSH_AHP_PROTOCOL_VERSIONS).toContain(version)
  })

  it('offers the newest speakable protocol first', () => {
    // The client is the wire implementation, so the head of the offered list
    // must be a version the installed SDK declares support for (or an
    // explicitly validated forward protocol that leads it).
    const preferred = DSH_AHP_PROTOCOL_VERSIONS[0]
    expect(preferred).toBeDefined()
    expect(SUPPORTED_PROTOCOL_VERSIONS.includes(preferred!) || VALIDATED_FORWARD_PROTOCOL_VERSIONS.includes(preferred!)).toBe(true)
    expect(DSH_AHP_PROTOCOL_VERSIONS.length).toBeGreaterThan(0)
  })

  it('extracts the server compatibility range from a negotiation rejection', () => {
    const error = new RpcError(AhpErrorCodes.UnsupportedProtocolVersion, 'incompatible', {
      supportedVersions: ['^0.9.0'],
    })
    const mismatch = ahpProtocolMismatch(error)
    expect(mismatch?.serverVersions).toEqual(['^0.9.0'])
    expect(formatAhpProtocolMismatch(mismatch!)).toContain('^0.9.0')
  })
})
