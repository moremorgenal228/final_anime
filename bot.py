    import os
    import asyncio
    import logging
    from io import BytesIO

    from aiogram import Bot, Dispatcher, types, F
    from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
    from aiogram.filters import Command
    import aiohttp

    # Config (read from env)
    TOKEN = os.getenv("BOT_TOKEN")
    ANIMEGAN_API_URL = os.getenv("ANIMEGAN_API_URL", "https://api.animegan.example/convert")
    ANIMEGAN_API_KEY = os.getenv("ANIMEGAN_API_KEY", "")  # optional

    # Channels to require subscription to (use public usernames, e.g. @nutsgirl)
    CHANNELS = ["@nutsgirl", "@zagruzchik", "@1offer", "@2offer", "@3offer"]

    if not TOKEN:
        raise SystemExit("Please set BOT_TOKEN environment variable")

    bot = Bot(token=TOKEN)
    dp = Dispatcher()

    logging.basicConfig(level=logging.INFO)

    def subscription_buttons():
        kb = InlineKeyboardMarkup(row_width=1)
        for ch in CHANNELS:
            kb.insert(InlineKeyboardButton(text=f"Подписаться: {ch}", url=f"https://t.me/{ch.lstrip('@')}"))
        kb.add(InlineKeyboardButton(text="ПРОВЕРИТЬ ПОДПИСКИ", callback_data="check_subs"))
        return kb

    async def is_user_subscribed(user_id: int) -> (bool, dict):
        """Check membership for all channels. Returns (all_subscribed, details dict)."""
        details = {}
        all_subscribed = True
        for ch in CHANNELS:
            try:
                member = await bot.get_chat_member(chat_id=ch, user_id=user_id)
                status = member.status
                subscribed = status in ("member", "creator", "administrator")
                details[ch] = subscribed
                if not subscribed:
                    all_subscribed = False
            except Exception as e:
                # If Telegram API denies or the bot isn't allowed, treat as not subscribed and continue.
                details[ch] = False
                all_subscribed = False
        return all_subscribed, details

    @dp.message(Command(commands=["start", "help"]))
    async def cmd_start(message: types.Message):
        text = (

            "Привет! Это бот аниме-обработки.

"
            "Важно: чтобы использовать бота, нужно **подписаться на все каналы** ниже. "
            "После подписки нажми кнопку «ПРОВЕРИТЬ ПОДПИСКИ» и отправь фото.

"
            "Нажми кнопку ниже, чтобы перейти на каналы."
        )
        await message.answer(text, reply_markup=subscription_buttons())

    @dp.callback_query(lambda c: c.data == "check_subs")
    async def callback_check_subs(query: CallbackQuery):
        user_id = query.from_user.id
        await query.message.edit_reply_markup()  # remove buttons to avoid double clicks
        checking = await query.message.answer("Проверяю подписки...")
        all_sub, details = await is_user_subscribed(user_id)
        await checking.delete()

        if all_sub:
            await query.message.answer("Все подписки подтверждены! Теперь пришли мне фото, и я обработаю его в аниме-стиле.")
        else:
            not_subs = [ch for ch, ok in details.items() if not ok]
            text = "Я не вижу подписки на следующие каналы:\n" + "\n".join(not_subs)

            text += "\n\nПожалуйста, подпишись на них и нажми кнопку 'ПРОВЕРИТЬ ПОДПИСКИ' снова."
            await query.message.answer(text, reply_markup=subscription_buttons())

    @dp.message(F.photo)
    async def photo_handler(message: types.Message):
        user_id = message.from_user.id
        await message.answer("Проверяю, подписан ли ты на все каналы...")
        all_sub, _ = await is_user_subscribed(user_id)
        if not all_sub:
            await message.answer("Похоже, ты не подписан на все каналы. Сначала подпишись, затем нажми 'ПРОВЕРИТЬ ПОДПИСКИ'.", reply_markup=subscription_buttons())
            return

        # User subscribed — proceed to process photo
        await message.answer("Подписки в порядке — обрабатываю изображение... Это может занять несколько секунд.")
        photo = message.photo[-1]
        file = await bot.get_file(photo.file_id)
        file_bytes = await bot.download_file(file.file_path)

        # Call AnimeGAN API (async)
        try:
            async with aiohttp.ClientSession() as session:
                headers = {}
                if ANIMEGAN_API_KEY:
                    headers['Authorization'] = f"Bearer {ANIMEGAN_API_KEY}"
                data = aiohttp.FormData()
                data.add_field('image', file_bytes, filename='photo.jpg', content_type='image/jpeg')
                async with session.post(ANIMEGAN_API_URL, data=data, headers=headers, timeout=60) as resp:
                    if resp.status == 200:
                        content = await resp.read()
                        bio = BytesIO(content)
                        bio.name = 'anime_result.jpg'
                        bio.seek(0)
                        await message.answer_photo(photo=bio, caption='Готово — аниме-версия твоего фото!')
                    else:
                        text = await resp.text()
                        await message.answer(f"Ошибка сервиса обработки (status={resp.status}): {text}")
        except Exception as e:
            await message.answer(f"Произошла ошибка при обращении к AnimeGAN API: {e}")
            return

    async def main():
        await dp.start_polling(bot, skip_updates=True)

    if __name__ == '__main__':
        asyncio.run(main())
