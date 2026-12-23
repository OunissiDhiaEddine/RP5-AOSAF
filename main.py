# SPDX-License-Identifier: GPL-2.0-only
import asyncio

import decky
from speaker_tune import tune


class Plugin:
    async def _main(self):
        self.lock = asyncio.Lock()
        try:
            await self._change(tune.refresh)
        except Exception:
            decky.logger.exception("could not refresh the installed tuning")

    async def _uninstall(self):
        await asyncio.to_thread(tune.uninstall)

    async def _change(self, function, *args):
        async with self.lock:
            await asyncio.to_thread(function, *args)

    async def get_status(self):
        return await asyncio.to_thread(tune.status)

    async def set_enabled(self, enabled):
        await self._change(tune.enable if enabled else tune.disable)
        return await self.get_status()

    async def set_loudness(self, value):
        await self._change(tune.set_loudness, value)
        return await self.get_status()
