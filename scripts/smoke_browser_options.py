"""Use the installed pinned Playwright browser by default, explicit local override only."""
import os


def chromium_options(args=None):
    opts={"headless":True}
    override=os.environ.get("CHROMIUM_PATH")
    if override:
        opts["executable_path"]=override
    if args is not None:
        opts["args"]=list(args)
    return opts
