# SPDX-License-Identifier: MIT

import ipaddress
import os

HAS_LINSTOR = True
LINSTOR_IMPORT_ERROR = None

try:
    import linstor
except ImportError as e:
    HAS_LINSTOR = False
    LINSTOR_IMPORT_ERROR = str(e)


LINSTOR_COMMON_ARGS = dict(
    controllers=dict(
        type='str',
        default=None,
    ),
    auth_token=dict(
        type='str',
        default=None,
        no_log=True,
    ),
    config_file=dict(
        type='path',
        default=None,
    ),
)


def linstor_argument_spec():
    """Base argument_spec dict shared by all LINSTOR modules."""
    return dict(LINSTOR_COMMON_ARGS)


def get_linstor_connection(module, unauthorized_ok=False):
    """Create and return a connected MultiLinstor instance.

    With unauthorized_ok=True an unauthorized connect (token
    authentication enabled but no usable token available) returns None
    instead of failing the module. Used by auth_init to detect an
    already initialized cluster without credentials.

    Client config file: the module 'config_file' parameter when it names
    an existing file, otherwise ~/.config/linstor/linstor-client.conf,
    otherwise /etc/linstor/linstor-client.conf (python-linstor reads the
    first one that exists).

    Controller URI resolution order (mirrors the linstor CLI):
    1. Module 'controllers' parameter (if provided)
    2. LS_CONTROLLERS environment variable
    3. [global] controllers= key of the client config file
    4. Fallback: linstor://localhost

    Steps 2-4 are handled by linstor.Config.get_controllers().
    SSL cert paths (certfile/keyfile/cafile) are read from 'config_file'
    alone when it is set, otherwise from the system and user config
    files, with user-level overriding system.

    Auth token resolution order (mirrors the linstor CLI):
    1. Module 'auth_token' parameter (if provided)
    2. [global] auth-token= key of the client config file
    3. /var/lib/linstor.d/auth.json fallback (handled inside
       python-linstor when no token is passed; satellite nodes only)
    """
    if not HAS_LINSTOR:
        module.fail_json(
            msg="python-linstor is required for this module. "
                "Install it with: pip install python-linstor. "
                "Import error: %s" % LINSTOR_IMPORT_ERROR)

    controllers_param = module.params.get('controllers')
    config_file = module.params.get('config_file')
    if config_file and not os.path.exists(config_file):
        config_file = None

    if controllers_param:
        uri_list = linstor.MultiLinstor.controller_uri_list(controllers_param)
    else:
        uri_list = linstor.Config.get_controllers(config_file_name=config_file)

    if not uri_list:
        uri_list = ['linstor://localhost']

    auth_token = module.params.get('auth_token')
    if not auth_token:
        auth_token = linstor.Config.get_section(
            'global', config_file).get('auth-token')

    try:
        if auth_token:
            # The auth_token keyword requires a python-linstor release with
            # token authentication support; only pass it when a token is set
            # so older python-linstor keeps working without one.
            lin = linstor.MultiLinstor(uri_list, auth_token=auth_token)
        else:
            lin = linstor.MultiLinstor(uri_list)

        # Read SSL cert paths from linstor-client.conf for HTTPS/mTLS
        # System config first, then XDG user config; user-level wins.
        import configparser
        config = configparser.ConfigParser()
        if config_file:
            config.read([config_file])
        else:
            xdg_config_home = os.environ.get(
                'XDG_CONFIG_HOME', os.path.expanduser('~/.config'))
            config.read([
                '/etc/linstor/linstor-client.conf',
                os.path.join(xdg_config_home, 'linstor', 'linstor-client.conf'),
            ])
        certfile = config.get('global', 'certfile', fallback=None)
        keyfile = config.get('global', 'keyfile', fallback=None)
        cafile = config.get('global', 'cafile', fallback=None)
        if certfile:
            lin.certfile = certfile
        if keyfile:
            lin.keyfile = keyfile
        if cafile:
            lin.cafile = cafile

        lin.connect()
    except linstor.LinstorError as e:
        if 'unauthorized' in str(e).lower():
            if unauthorized_ok:
                return None
            if not auth_token:
                module.fail_json(
                    msg="LINSTOR controller at %s requires token "
                        "authentication, but no token was found. Set the "
                        "auth_token parameter, add auth-token to "
                        "linstor-client.conf, or run the linbit.linstor.auth_init "
                        "role to initialize and save a token." % ', '.join(uri_list))
        module.fail_json(
            msg="Failed to connect to LINSTOR controller at %s: %s" % (
                ', '.join(uri_list), str(e)))

    return lin


def format_api_reply(reply):
    """One line for an error reply, with the cause, correction, details and error report IDs.

    str(reply) in python-linstor is only the message, or "ERRO:NoneType"
    when the controller sent none.
    """
    parts = [str(reply) if reply.message else 'ERRO:no message']
    for label, value in (
            ('cause', reply.cause),
            ('correction', reply.correction),
            ('details', reply.details)):
        if value:
            parts.append('%s: %s' % (label, ' '.join(str(value).split())))
    if reply.error_report_ids:
        parts.append('error reports: %s' % ', '.join(reply.error_report_ids))
    if len(parts) == 1:
        return parts[0]
    return '%s (%s)' % (parts[0], '; '.join(parts[1:]))


def format_api_errors(replies):
    """Join the error replies in a python-linstor reply list, nested lists included."""
    errors = []
    for reply in replies:
        items = reply if isinstance(reply, list) else [reply]
        for item in items:
            if hasattr(item, 'ret_code') and not linstor.Linstor.all_api_responses_no_error([item]):
                errors.append(format_api_reply(item))
    return ' | '.join(errors)


def format_linstor_exception(exc):
    """str(exc), or the formatted error replies of a LinstorApiCallError."""
    if HAS_LINSTOR and isinstance(exc, linstor.LinstorApiCallError):
        errors = format_api_errors(exc.all_errors())
        if errors:
            return errors
    return str(exc)


def check_api_response(module, replies, action_description):
    """Check python-linstor API responses for errors.

    Calls module.fail_json with error details if any response indicates failure.
    """
    if not linstor.Linstor.all_api_responses_no_error(replies):
        module.fail_json(
            msg="LINSTOR API error during '%s': %s" % (
                action_description, format_api_errors(replies) or str(replies)))


_DRBD_OPTION_PREFIXES = (
    'DrbdOptions/Net/',
    'DrbdOptions/Disk/',
    'DrbdOptions/Resource/',
    'DrbdOptions/PeerDevice/',
)


def linstor_prop_value(key, value):
    """Return a property value as the string LINSTOR expects for its key.

    Only a bool is converted: DRBD on/off options take only yes or no,
    LINSTOR stores its own boolean properties as true or false, and Aux/
    values are stored verbatim. Every other value is sent as written.
    """
    key = str(key)
    if isinstance(value, bool) and not key.startswith('Aux/'):
        if key.startswith(_DRBD_OPTION_PREFIXES):
            return 'yes' if value else 'no'
        return 'true' if value else 'false'
    return str(value)


def _prop_values_equal(key, current, desired):
    """Return whether LINSTOR holds the desired value already.

    LINSTOR can store a quoted boolean other than as written, such as True
    as true, so outside Aux/ the words yes and true match, as do no and false.
    """
    current = str(current)
    desired = str(desired)
    if current == desired:
        return True
    if str(key).startswith('Aux/'):
        return False
    words = {current.lower(), desired.lower()}
    return words <= {'yes', 'true'} or words <= {'no', 'false'}


def compute_property_diff(current_props, desired_props, delete_props=None,
                          linstor_props=True):
    """Compare current and desired properties, return changes needed.

    With linstor_props false, as for key-value store entries, values are
    compared and sent as plain strings, without the boolean equivalence of
    _prop_values_equal.

    Returns:
        tuple: (props_to_set, props_to_delete) where props_to_set is a dict
               of properties to create/update and props_to_delete is a list
               of property keys to remove.
    """
    props_to_set = {}
    props_to_delete = []

    if desired_props:
        for key, value in desired_props.items():
            value = linstor_prop_value(key, value) if linstor_props else str(value)
            current_value = current_props.get(key)
            if current_value is None:
                props_to_set[key] = value
            elif linstor_props:
                if not _prop_values_equal(key, current_value, value):
                    props_to_set[key] = value
            elif str(current_value) != value:
                props_to_set[key] = value

    if delete_props:
        for key in delete_props:
            if key in current_props:
                props_to_delete.append(key)

    return props_to_set, props_to_delete


DRBD_CATEGORY_MAP = {
    'resource': 'Resource',
    'net': 'Net',
    'disk': 'Disk',
    'peer_device': 'PeerDevice',
}


def flatten_drbd_options(drbd_options):
    """Convert nested drbd_options dict to flat DrbdOptions/ properties."""
    flat = {}
    if not drbd_options:
        return flat
    for category, options in drbd_options.items():
        category_key = DRBD_CATEGORY_MAP.get(category, category.capitalize())
        if options:
            for key, value in options.items():
                prop_key = 'DrbdOptions/%s/%s' % (category_key, key)
                flat[prop_key] = linstor_prop_value(prop_key, value)
    return flat


CONNECTION_PATHS_NAMESPACE = 'Paths'


# The controller refuses to delete its own connection properties, such as the DRBD Proxy AutoEnable flag
CONNECTION_USER_PROPERTY_PREFIXES = ('DrbdOptions/', 'Aux/', CONNECTION_PATHS_NAMESPACE + '/')


def same_node_pair(nodes, node_a, node_b):
    """Return whether a connection between node_a and node_b joins the two nodes in nodes."""
    wanted = sorted(n.lower() for n in nodes)
    return wanted == sorted([node_a.lower(), node_b.lower()])


def stored_node_names(nodes, node_a, node_b):
    """Return nodes in their given order, spelled the way LINSTOR stores them."""
    stored = {node_a.lower(): node_a, node_b.lower(): node_b}
    return [stored.get(n.lower(), n) for n in nodes]


def connection_paths(props):
    """Return the connection paths in props as {path: {node: interface}}."""
    prefix = CONNECTION_PATHS_NAMESPACE + '/'
    paths = {}
    for key, value in props.items():
        if not key.startswith(prefix):
            continue
        parts = key[len(prefix):].split('/')
        if len(parts) == 2:
            paths.setdefault(parts[0], {})[parts[1]] = value
    return paths


def connection_property_changes(module, nodes, current_props):
    """Return (props_to_set, props_to_delete) for a node or resource connection module.

    nodes holds the two node names as LINSTOR stores them, which path keys must use.
    Reads the properties, drbd_options, delete_properties, paths, delete_paths and
    state options. With state absent every property a user can set is deleted.
    """
    if module.params['state'] == 'absent':
        return {}, sorted(k for k in current_props if k.startswith(CONNECTION_USER_PROPERTY_PREFIXES))

    paths = module.params['paths'] or {}
    delete_paths = module.params['delete_paths'] or []

    both_listed = sorted(set(paths) & set(delete_paths))
    if both_listed:
        module.fail_json(msg="Paths both set and deleted: %s" % ', '.join(both_listed))
    slashed = sorted(name for name in list(paths) + delete_paths if '/' in name)
    if slashed:
        module.fail_json(msg="Path names cannot contain '/': %s" % ', '.join(slashed))

    stored = dict((n.lower(), n) for n in nodes)
    desired = dict(module.params['properties'] or {})
    desired.update(flatten_drbd_options(module.params['drbd_options']))
    for name, ends in paths.items():
        ends = ends or {}
        if sorted(n.lower() for n in ends) != sorted(stored):
            module.fail_json(
                msg="Path '%s' must name an interface for each node of the connection, %s" % (
                    name, ' and '.join(nodes)))
        for node, interface in ends.items():
            desired['%s/%s/%s' % (CONNECTION_PATHS_NAMESPACE, name, stored[node.lower()])] = interface

    delete_props = list(module.params['delete_properties'] or [])
    for name in delete_paths:
        prefix = '%s/%s/' % (CONNECTION_PATHS_NAMESPACE, name)
        delete_props.extend(k for k in current_props if k.startswith(prefix))

    return compute_property_diff(current_props, desired, delete_props)


def connection_argument_spec():
    """argument_spec shared by the node_connection and resource_connection modules."""
    argument_spec = linstor_argument_spec()
    argument_spec.update(dict(
        nodes=dict(type='list', elements='str', required=True),
        state=dict(type='str', default='present', choices=['present', 'absent']),
        drbd_options=dict(type='dict', default={}),
        properties=dict(type='dict', default={}),
        delete_properties=dict(type='list', elements='str', default=[]),
        paths=dict(type='dict', default={}),
        delete_paths=dict(type='list', elements='str', default=[]),
    ))
    return argument_spec


def check_node_pair(module):
    """Fail the module unless the nodes option names two different nodes."""
    nodes = module.params['nodes']
    if len(nodes) != 2 or nodes[0].lower() == nodes[1].lower():
        module.fail_json(msg="nodes must name two different nodes, got %s" % nodes)


def same_ip(a, b):
    """Compare two IP addresses by value, so different spellings of the same IPv6 address match."""
    try:
        return ipaddress.ip_address(a) == ipaddress.ip_address(b)
    except ValueError:
        return a == b


def parse_size(size_str):
    """Convert a human-readable size string to KiB.

    Accepts formats like '1G', '500M', '100K', '1T', '1024' (bytes).
    Uses linstor.SizeCalc when available.
    """
    if not HAS_LINSTOR:
        raise ValueError("python-linstor is required for size parsing")

    return linstor.SizeCalc.auto_convert(str(size_str), linstor.SizeCalc.UNIT_KiB)
