#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-only
"""Host-side fabric selection for start.sh; no network or process mutations."""
import ipaddress
import re
import sys

NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9_.-]*\Z')
SLOT = re.compile(r'[0-9A-Fa-f]{2}:[0-9A-Fa-f]{2}\.[0-9A-Fa-f]\Z')


def inventory(text):
    ports = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) not in (3, 4):
            raise ValueError('invalid fabric inventory entry')
        hca, interface, cidr = fields[:3]
        slot = fields[3] if len(fields) == 4 else None
        if not NAME.fullmatch(hca) or not NAME.fullmatch(interface):
            raise ValueError('invalid device name in fabric inventory')
        if slot is not None and not SLOT.fullmatch(slot):
            raise ValueError('invalid PCI slot in fabric inventory')
        address = ipaddress.IPv4Interface(cidr)
        item = (hca, interface, address, slot)
        if item not in ports:
            ports.append(item)
    return ports


def selection(ports, hcas, interface, label):
    names = hcas.split(',') if hcas else []
    if names and (any(not NAME.fullmatch(n) for n in names) or len(names) != len(set(names))):
        raise ValueError(f'{label}_FABRIC_HCA must be a comma-separated list of unique device names')
    if interface and not NAME.fullmatch(interface):
        raise ValueError(f'{label}_FABRIC_INTERFACE is invalid')
    for name in names:
        if not any(p[0] == name for p in ports):
            raise ValueError(f'{label}_FABRIC_HCA: {name} is missing, down, or has no IPv4 address')
    primary = [p for p in ports if (not names or p[0] == names[0]) and (not interface or p[1] == interface)]
    if not primary:
        raise ValueError(f'{label}: no active addressed RDMA interface matches the overrides')
    return primary, names


def same_link(a, b):
    return a[2].network == b[2].network and a[2].ip != b[2].ip


def resolve(left, right, lhca='', rhca='', liface='', riface='', leader_address=''):
    left, right = inventory(left), inventory(right)
    lp, ln = selection(left, lhca, liface, 'LEADER')
    rp, rn = selection(right, rhca, riface, 'WORKER')
    if leader_address:
        address = ipaddress.IPv4Address(leader_address)
        lp = [p for p in lp if p[2].ip == address]
        if not lp:
            raise ValueError('LEADER_ADDRESS is not on the selected leader fabric interface')
    pairs = [(a, b) for a in lp for b in rp if same_link(a, b)]
    # A single ConnectX-7 cable on GB10 exposes two PCIe-domain RDMA devices
    # sharing one PCI bus:dev.fn slot (e.g. rocep1s0f0 + roceP2p1s0f0). When
    # auto-discovering with no explicit rail list and every matching pair shares
    # the exact same single physical cable slot on both Sparks (with distinct
    # RDMA devices per rail), pair all rails on that cable in subnet order.
    if (len(pairs) > 1 and not ln and not rn and not liface and not riface
            and not leader_address
            and all(a[3] is not None and b[3] is not None for a, b in pairs)
            and len({a[3] for a, _ in pairs}) == 1
            and len({b[3] for _, b in pairs}) == 1
            and len({a[0] for a, _ in pairs}) == len(pairs)
            and len({b[0] for _, b in pairs}) == len(pairs)):
        ordered = sorted(pairs, key=lambda pair: pair[0][2].network)
        a, b = ordered[0]
        ln = [x[0] for x, _ in ordered]
        rn = [y[0] for _, y in ordered]
    elif len(pairs) != 1:
        reason = 'no matching' if not pairs else 'ambiguous'
        raise ValueError(f'{reason} fabric discovery ({len(pairs)} candidate pairs); set '
                         'LEADER_FABRIC_HCA/INTERFACE and WORKER_FABRIC_HCA/INTERFACE')
    else:
        a, b = pairs[0]
        ln, rn = ln or [a[0]], rn or [b[0]]
    if len(ln) != len(rn):
        raise ValueError('leader and worker must specify the same number of ordered RDMA rails')
    # Every extra rail needs one unique addressed match to the selected peer.
    # Merely being active (or sharing a PCI function) does not prove a peer link.
    for index, (lh, rh) in enumerate(zip(ln, rn)):
        matches = [(x, y) for x in left for y in right if x[0] == lh and y[0] == rh and same_link(x, y)]
        if index == 0:
            matches = [(x, y) for x, y in matches if x == a and y == b]
        if len(matches) != 1:
            raise ValueError(f'RDMA rail {index + 1} ({lh}, {rh}) has {len(matches)} peer matches; '
                             'exclude backchannels and ambiguous addresses')
    return [','.join(ln), a[1], str(a[2].ip), ','.join(rn), b[1], str(b[2].ip)]


def main():
    try:
        print(' '.join(resolve(*sys.argv[1:])))
    except (ValueError, TypeError) as error:
        print(f'fabric: {error}', file=sys.stderr)
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
