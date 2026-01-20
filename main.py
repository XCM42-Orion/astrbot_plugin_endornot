from astrbot.api.event.filter import event_message_type, EventMessageType
from astrbot.api.star import Star, register
from astrbot.api.event import AstrMessageEvent
from astrbot import logger
from astrbot.api import AstrBotConfig
from collections import defaultdict
import json
import asyncio

@register("astrbot_plugin_endornot", "M42", "小模型判断是否说完", "0.1.0")
class FinishJudgePlugin(Star):
    def __init__(self, context, config: AstrBotConfig):
        super().__init__(context)
        self.buffers = defaultdict(list)
        self.config = config
        self.provider_id = config.get("model_provider_id", None)

    async def judge_finished(self, text: str) -> bool:
        prompt = f"""
            你是一个对话是否应该回复判断助手。注意用户是在网上说话，所以你觉得应该回复的时候就回复。
            判断标准：
            1. 表达完整：用户已经提出了一个完整的问题、陈述或请求
            2. 语气结束：用户的最后一句话有明显的结束语气
            3. 语义完整：用户表达了一个相对完整的意思
            4. 明确提问：用户明确提出了问题
            注意不要用标点符号有无作为判断标准，因为用户是在网上说话
            需要等待更多输入的情况（判断为“没说完”）：
            - 用户只说了一半的话（如：“我感觉...”、“那个...”）
            - 只有感叹词或开场白（如：“唉”、“那个”、“话说”）
            - 句子以连接词或未完成结构结尾（如：“因为...”、“所以...”、“虽然...”）
            - 明显是对话的开头，还未进入正题
            应该回复的情况（判断为“说完了”）：
            - 用户提出了明确的问题
            - 用户完成了一个完整的陈述
            - 用户表达了清晰的需求或请求
            - 对话有明显的结束标志（如：“你怎么看？”、“怎么办？”）
            - 用户表示想让你回复或在语气中透露出这种意思
            输出格式：
            请只输出一个单词：
            - 如果用户说完了，输出：C
            - 如果用户没说完，输出：I
            用户输入：
            {text}
            """

        result = await self.context.llm_generate(
            prompt=prompt,
            chat_provider_id=self.provider_id,   # ← 小模型
        )

        result_text = result.completion_text

        logger.info("结束判断结果：%s", result.completion_text)

        try:
            if 'C' in result_text:
                return True
            elif 'I' in result_text:
                return False
        except Exception:
            logger.warning("解析结束判断结果失败，结果内容：%s", result)
            return True  # 兜底：宁可回答也别卡死


    @event_message_type(EventMessageType.PRIVATE_MESSAGE)
    async def on_private_message(self, event: AstrMessageEvent):
        if event.message_obj.message_str:
            if event.message_obj.message_str[0] == "/":
                return
            uid = event.unified_msg_origin
            text = event.message_obj.message_str.strip()

            # 1. 缓存消息
            self.buffers[uid].append(text)

            # 2. 用【累计消息】判断
            buffered_text = "\n".join(self.buffers[uid])
            finished = await self.judge_finished(buffered_text)

            if finished:
                # 3. 直接触发大模型
                logger.info("用户 %s 判断为已说完，立即触发", uid)
                return

            event.stop_event()


