"""Chat Completions transport details for the two additional designers."""
import json
import re
from urllib.parse import urlsplit


DESIGN_PROVIDERS = frozenset({'deepseek', 'qwen'})
CHAT_PATH = '/chat/completions'
DEEPSEEK_BASE = 'https://api.deepseek.com/v1'
QWEN_PATH = '/compatible-mode/v1'


def qwen_base(url):
    parsed = urlsplit(url)
    official_host = re.fullmatch(
        r'[a-z0-9][a-z0-9-]*\.(ap-southeast-1|us-east-1|cn-beijing|cn-hongkong|ap-northeast-1|eu-central-1)\.maas\.aliyuncs\.com',
        parsed.hostname or '',
    )
    service_host = parsed.hostname in {
        'dashscope.aliyuncs.com', 'dashscope-intl.aliyuncs.com', 'maas.qianwenaiapi.com',
    }
    if (parsed.scheme != 'https' or not (official_host or service_host) or parsed.netloc != parsed.hostname
            or parsed.path.rstrip('/') != QWEN_PATH or parsed.query or parsed.fragment):
        raise ValueError('Use an official Alibaba Cloud Model Studio HTTPS endpoint for Qwen')
    return url.rstrip('/')


def thinking_parameters(provider, effort):
    if provider == 'deepseek':
        return {'thinking': {'type': 'enabled'}, 'reasoning_effort': effort}
    return {'enable_thinking': True, 'preserve_thinking': True, 'reasoning_effort': effort}


def chat_output_parameter(model):
    return 'max_completion_tokens' if model == 'qwen4-max' else 'max_tokens'


def input_reserve(body):
    # Reserve a token per text byte plus framing. JPEG tool previews are capped at
    # 1600px per side by the worker and are billed as images, not as base64 text.
    def without_image_data(value):
        if isinstance(value, dict):
            if value.get('type') == 'image_url':
                return 'X' * 16384
            return {key: without_image_data(item) for key, item in value.items()}
        if isinstance(value, list):
            return [without_image_data(item) for item in value]
        return value

    context = {key: body[key] for key in ('messages', 'tools')}
    return len(json.dumps(without_image_data(context), ensure_ascii=False).encode()) + 2048
