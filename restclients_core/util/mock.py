# Copyright 2026 UWIT, University of Washington
# SPDX-License-Identifier: Apache-2.0

import json
import os
import re
from os.path import dirname, isfile, join
from urllib.parse import unquote

from restclients_core.exceptions import DataFailureException
from restclients_core.models import MockHTTP


def load_resource_from_path(resource_dir,
                            service_name,
                            implementation_name,
                            url,
                            headers):
    if url == "///":
        # Just a placeholder to put everything else in an else.
        # If there are things that need dynamic work, they'd go here
        pass
    else:
        response = MockHTTP()
        response.status = 404
        response.headers = None
        RESOURCE_ROOT = os.path.join(resource_dir,
                                     service_name,
                                     implementation_name)
        orig_file_path = RESOURCE_ROOT + url

        handle = open_file(orig_file_path)
        if handle is not None:
            response.status = 200
            response.data = handle.read()
            handle.close()

        header_handle = open_file(orig_file_path + ".http-headers")
        if header_handle is not None:
            __read_header(header_handle, response, service_name)
            header_handle.close()

        # Check query permutations even on success
        # so that if there are multiple files we throw an exception
        if "?" in url:
            handle = attempt_open_query_permutations(
                url, orig_file_path, False)
            if handle is not None:
                if response.status == 404:
                    response.status = 200
                    response.data = handle.read()
                handle.close()

            header_handle = attempt_open_query_permutations(
                url, orig_file_path, True)
            if header_handle is not None:
                if response.headers is None:
                    __read_header(header_handle, response, service_name)
                header_handle.close()

        return response


def __read_header(header_handle, response, service_name):
    try:
        data = header_handle.read()
        file_values = json.loads(data)

        if response.headers is None:
            response.headers = {
                "X-Data-Source": service_name + " file mock data",
            }

        if "headers" in file_values:
            response.headers.update(file_values['headers'])

            if 'status' in file_values:
                response.status = file_values['status']
        else:
            response.headers.update(file_values)
    except UnicodeDecodeError:
        pass
    except OSError:
        pass


def convert_to_platform_safe(dir_file_name):
    """
    :param dir_file_name: a string to be processed
    :return: a string with all the reserved characters replaced
    """
    return re.sub(r'[\?|<>=:*,;+&"@$]', '_', dir_file_name)


def open_file(orig_file_path):
    """
    Taking in a file path, attempt to open mock data files with it.
    """
    unquoted = unquote(orig_file_path)
    paths = [
        convert_to_platform_safe(orig_file_path),
        f"{convert_to_platform_safe(orig_file_path)}/index.html",
        orig_file_path,
        f"{orig_file_path}/index.html",
        convert_to_platform_safe(unquoted),
        f"{convert_to_platform_safe(unquoted)}/index.html",
        unquoted,
        f"{unquoted}/index.html",
        ]

    handle = None
    for path in paths:
        try:
            handle = open(path, "rb")  # noqa: SIM115
            break
        except OSError:
            pass

    return handle

def attempt_open_query_permutations(url, orig_file_path, is_header_file):
    """
    Attempt to open a given mock data file with different permutations of the
    query parameters
    """
    directory = dirname(convert_to_platform_safe(orig_file_path)) + "/"

    # get all filenames in directory
    try:
        filenames = [f for f in os.listdir(directory)
                     if isfile(join(directory, f))]
    except OSError:
        return

    # ensure that there are not extra parameters on any files
    if is_header_file:
        filenames = [f for f in filenames if ".http-headers" in f]
        filenames = [f for f in filenames if
                     _compare_file_name(orig_file_path + ".http-headers",
                                        directory,
                                        f)]
    else:
        filenames = [f for f in filenames if ".http-headers" not in f]
        filenames = [f for f in filenames if _compare_file_name(orig_file_path,
                                                                directory,
                                                                f)]

    url_parts = url.split("/")
    url_parts = url_parts[len(url_parts) - 1].split("?", 1)

    base = convert_to_platform_safe(unquote(url_parts[0]))
    params, method_suffix = _split_http_method(url_parts[1])

    params = [convert_to_platform_safe(unquote(p)) for p in params.split("&")]

    matched_files = []
    for f in filenames:
        if is_header_file and not f.endswith(".http-headers"):
            continue
        stem = f.removesuffix(".http-headers") if is_header_file else f
        stem, f_method_suffix = _split_http_method(stem)
        normalized_stem = convert_to_platform_safe(unquote(stem))
        if (f_method_suffix == method_suffix and
                normalized_stem.startswith(base) and
                all(param in normalized_stem for param in params)):
            matched_files.append(f)

    filenames = matched_files

    # if we only have one file, return it
    if len(filenames) == 1:
        path = join(directory, filenames[0])
        return open_file(path)

    # if there is more than one file, raise an exception
    if len(filenames) > 1:
        raise DataFailureException(url,
                                   "Multiple mock data files matched the " +
                                   "parameters provided!",
                                   404)


def _split_http_method(value):
    match = re.search(
        r"\.(GET|HEAD|POST|PUT|DELETE|PATCH|OPTIONS)$", value
    )
    if match:
        suffix = match.group(0)
        return value[:-len(suffix)], suffix
    return value, ""


def _compare_file_name(orig_file_path, directory, filename):
    return (len(unquote(orig_file_path)) - len(unquote(directory)) ==
            len(unquote(filename)))
