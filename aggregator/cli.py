#!/usr/bin/env python3

import argparse
import sys

import requests

from aggregator.model import Subscription
from aggregator.service import FeedError, FeedService
from syndicate import open_feed_service


def build_parser():
    parser = argparse.ArgumentParser(
        prog="syndicate",
        description="Very simple RSS feed cli",
        epilog="Repository: https://github.com/HermesPasser/syndicate",
    )

    resources = parser.add_subparsers(dest="resource")

    channel = resources.add_parser("channel", help="Channel management")
    channel_actions = channel.add_subparsers(dest="action", required=True)

    add = channel_actions.add_parser("add", help="Add a channel")
    add.add_argument("url", help="RSS feed url")
    add.add_argument("--name", help="Overrides the channel name")

    channel_actions.add_parser("list", help="List the channels")

    show = channel_actions.add_parser("show", help="Show the channel details")
    show.add_argument(
        "channel", help="Channel identifier (feed url, channel display name)"
    )

    remove = channel_actions.add_parser("remove", help="Remove a channel")
    remove.add_argument(
        "channel", help="Channel identifier (feed url, channel display name)"
    )

    # TODO: traduzir en
    refresh = channel_actions.add_parser("refresh", help="Update the feed")
    refresh.add_argument(
        "channel",
        nargs="?",
        help="Canal a atualizar; sem argumento, atualiza todos",
    )

    rename = channel_actions.add_parser("rename", help="Renomear um canal")
    rename.add_argument("channel", help="Nome ou identificador atual do canal")
    rename.add_argument("new_name", help="Novo nome para o canal")

    # rss item ...
    item = resources.add_parser("item", help="Ler e gerenciar itens")
    item_actions = item.add_subparsers(dest="action", required=True)

    list_items = item_actions.add_parser("list", help="Listar itens")
    list_items.add_argument("channel", nargs="?", help="Filtrar por canal")
    list_items.add_argument(
        "--unread",
        action="store_true",
        help="Mostrar somente itens não lidos",
    )
    list_items.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Número máximo de itens",
    )

    for action, help_text in (
        ("read", "Exibir o conteúdo de um item"),
        ("open", "Abrir o link de um item no navegador"),
        ("mark-read", "Marcar um item como lido"),
        ("mark-unread", "Marcar um item como não lido"),
        ("download", "Baixar o enclosure de um item"),
    ):
        item_command = item_actions.add_parser(action, help=help_text)
        item_command.add_argument("id", help="Identificador do item")
        if action == "download":
            item_command.add_argument(
                "--output",
                "-o",
                help="Caminho de destino do arquivo",
            )

    mark_all = item_actions.add_parser(
        "mark-all-read",
        help="Marcar itens como lidos",
    )
    mark_all.add_argument(
        "channel",
        nargs="?",
        help="Limitar a ação a um canal",
    )

    # rss search ...
    search = resources.add_parser("search", help="Buscar itens")
    search.add_argument("term", help="Termo de busca")
    search.add_argument("--channel", help="Limitar a busca a um canal")

    # Ajuda e versão
    resources.add_parser("help", help="Mostrar ajuda")
    resources.add_parser("version", help="Mostrar versão")

    # Needs to be defined after the subparsers
    parser.set_defaults(resource="channel", action="list")

    return parser


def print_unread(service: FeedService, subscription: Subscription):
    for item in service.items(subscription.id, only_unread=True):
        feed_item = item.feed_item
        print(
            feed_item.pub_date.isoformat() if feed_item.pub_date else "Unknown date",
            feed_item.title,
            feed_item.link,
        )


# TODO: download attachments
def cli_main():
    service = open_feed_service()
    args = build_parser().parse_args()

    def handle_channel_cli(args: argparse.Namespace):
        match args.action:
            case "add":
                print("fetching and saving rss")
                subscription = service.add_subscription(args.url, args.name)
                print(f"added {subscription.name}")
            case "remove":
                ...
            case "list":
                print("\ntitle\n-")
                for subscription in service.subscriptions():
                    print(subscription.name)
            case "show":
                raise NotImplementedError
            case "refresh":
                # TODO: i think this should just sync, not show the new feed items
                #       (should show how many items were updated instead)
                if args.channel:
                    subscription = service.find_subscription(args.channel)
                    service.refresh(subscription)
                    print_unread(service, subscription)
                else:
                    for subscription, result in service.refresh_all():
                        if isinstance(result, Exception):
                            print(f"{subscription.name}: {result}", file=sys.stderr)
                        else:
                            print(f"{subscription.name}: {len(result)} new item(s)")

            case "rename":
                raise NotImplementedError

    def handle_item_cli(args: argparse.Namespace):
        match args.action:
            case "list":
                raise NotImplementedError

            case _:
                raise NotImplementedError

    try:
        match args.resource:
            case "channel":
                handle_channel_cli(args)
            case "item":
                handle_item_cli(args)
    except (FeedError, requests.RequestException) as error:
        print(error, file=sys.stderr)
        sys.exit(1)
    finally:
        service.close()


if __name__ == "__main__":
    cli_main()
